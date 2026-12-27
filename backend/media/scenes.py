"""Потоковая выборка изображения. Скачок отличий не доказывает монтажную склейку."""

import asyncio
import math
import statistics
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from ..domain import Model
from ..local.ollama import LocalError
from ..local.resources import Limits
from .options import Span
from .probe import MediaInfo
from .process import command, launch, output, source

WIDTH, HEIGHT = 128, 72
FRAME = WIDTH * HEIGHT * 3
MAX_FRAMES = 54000
STATIC_MIN = 6


class FrameTime(Model):
    time: float
    reason: str


class Change(Model):
    time: float
    delta: float
    abrupt: bool


class Motion(Span):
    factor: float


class Density(Span):
    changes: int
    mean_delta: float


class Scenes(Model):
    method: str
    fps: float
    sampled: int
    frames: list[FrameTime]
    changes: list[Change]
    static: list[Span]
    zooms: list[Motion]
    localized_motion: list[Span]
    scenes: list[Span]
    mean: float
    median: float
    longest: list[Span]
    distribution: list[Density]


@dataclass
class Candidate:
    time: float
    signature: bytes
    priority: float
    reason: str


def distance(a: bytes, b: bytes):
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)


def select_frames(candidates: list[Candidate], clip: Span, count: int):
    # На каждом шаге обновляем расстояние до ближайшей уже выбранной
    # миниатюры. Цветные сигнатуры остаются только в памяти задания.
    if count < 1 or not candidates:
        return []
    first = min(candidates, key=lambda c: abs(c.time - (clip.start + min(0.5, clip.length / 2))))
    picked = [first]
    pool = [(c, 255.0, clip.length) for c in candidates if c is not first]
    while len(picked) < count and pool:
        last = picked[-1]
        next_pool = []
        for c, d, gap in pool:
            d = min(d, distance(c.signature, last.signature))
            gap = min(gap, abs(c.time - last.time))
            if d >= 7.5 and gap >= min(0.5, clip.length / count):
                next_pool.append((c, d, gap))
        if not next_pool:
            break

        def rank(entry):
            c, d, gap = entry
            return c.priority + min(2, d / 25) + min(3, 2 * gap * count / clip.length)

        selected = max(next_pool, key=rank)
        picked.append(selected[0])
        next_pool.remove(selected)
        pool = next_pool
    return [FrameTime(time=c.time, reason=c.reason) for c in sorted(picked, key=lambda c: c.time)]


def frame_limit(seconds: float, limits: Limits, available_mib: int | None = None):
    maximum = limits.frames
    if available_mib is not None and available_mib < 450:
        maximum = min(maximum, 3)
    return min(maximum, 1 if seconds < 2 else 2 + math.ceil(seconds / 13))


class Features:
    """OpenCV добавляет оптический поток. Без колёс сохраняется базовое сравнение FFmpeg."""

    def __init__(self):
        try:
            import cv2
            import numpy as np
        except (ImportError, OSError):
            self.cv = None
        else:
            self.cv, self.np = cv2, np
        self.previous = None
        self.anchor = None
        self.gray = None

    def scale(self, gray):
        cv = self.cv
        points = cv.goodFeaturesToTrack(self.gray, 60, 0.02, 5)
        if points is None or len(points) < 12:
            return None
        targets, status, _ = cv.calcOpticalFlowPyrLK(
            self.gray, gray, points, None, winSize=(11, 11), maxLevel=2
        )
        mask = status.ravel() == 1
        if mask.sum() < 12:
            return None
        origins = points[mask].reshape(-1, 2)
        if self.np.ptp(origins[:, 0]) < WIDTH * 0.4 or self.np.ptp(origins[:, 1]) < HEIGHT * 0.4:
            return None
        transform, inliers = cv.estimateAffinePartial2D(
            origins, targets[mask].reshape(-1, 2), ransacReprojThreshold=1.4
        )
        if transform is None or inliers.mean() < 0.8:
            return None
        factor = math.hypot(transform[0, 0], transform[1, 0])
        if 0.8 < factor < 1.25 and abs(factor - 1) > 0.012 and abs(transform[1, 0]) < 0.06:
            return factor
        return None

    def compare(self, data):
        cv = self.cv
        factor = None
        localized = False
        if cv is None:
            # Сетка цветных точек, 32 x 18, без декодирования полного ролика в память.
            signature = b"".join(
                data[i : i + 3]
                for y in range(0, HEIGHT, 4)
                for i in range(y * WIDTH * 3, (y + 1) * WIDTH * 3, 12)
            )
            image = signature
            delta = distance(image, self.previous) if self.previous is not None else 0
            drift = distance(image, self.anchor) if self.anchor is not None else 0
        else:
            image = self.np.frombuffer(data, dtype=self.np.uint8).reshape(HEIGHT, WIDTH, 3)
            signature = cv.resize(image, (32, 18), interpolation=cv.INTER_AREA).tobytes()
            gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)

            def diff(other):
                return sum(cv.mean(cv.absdiff(image, other))[:3]) / 3 if other is not None else 0

            delta = diff(self.previous)
            drift = diff(self.anchor)
            if self.gray is not None and 1.0 <= delta < 24:
                changed = cv.countNonZero(
                    cv.threshold(cv.absdiff(self.gray, gray), 25, 255, cv.THRESH_BINARY)[1]
                ) / (WIDTH * HEIGHT)
                localized = 0.015 <= changed <= 0.32
            if self.gray is not None and 2.8 <= delta < 30:
                try:
                    factor = self.scale(gray)
                except cv.error:
                    pass
            self.gray = gray
        stable = delta < 2.8 and drift < 5.0
        if not stable or self.anchor is None:
            self.anchor = image
        self.previous = image
        return signature, delta, stable, factor, localized and factor is None


class Scanner:
    def __init__(self, clip: Span, fps: float, limit: int):
        self.clip, self.fps, self.limit = clip, fps, limit
        self.features = Features()
        self.n = 0
        self.changes: list[Change] = []
        self.static: list[Span] = []
        self.anchor = clip.start
        self.zooms: list[Motion] = []
        self.local_runs: list[Span] = []
        self.local_start = None
        self.motion = []
        self.candidates: dict[tuple, Candidate] = {}
        self.previous_delta = 0.0
        self.buckets = [[0, 0.0, 0] for _ in range(min(12, max(1, math.ceil(clip.length / 5))))]
        self.after_change = None

    def finish_static(self, end):
        if end - self.anchor >= STATIC_MIN:
            self.static.append(Span(start=self.anchor, end=end))
        self.anchor = end

    def finish_motion(self):
        if len(self.motion) >= 2:
            factor = math.prod(v for _, v in self.motion)
            if 0.1 < factor < 10 and abs(factor - 1) >= 0.08:
                self.zooms.append(
                    Motion(
                        start=max(self.clip.start, round(self.motion[0][0] - 1 / self.fps, 3)),
                        end=self.motion[-1][0],
                        factor=round(factor, 2),
                    )
                )
        self.motion = []

    def finish_local(self, t):
        if self.local_start is not None and self.fps >= 3 and t - self.local_start >= 0.65:
            self.local_runs.append(Span(start=self.local_start, end=t))
        self.local_start = None

    def add(self, signature, delta, stable, factor, localized=False):
        rel = self.n / self.fps
        self.n += 1
        t = round(self.clip.start + rel, 4)
        if t >= self.clip.end:
            return
        i = min(len(self.buckets) - 1, int(rel / self.clip.length * len(self.buckets)))
        bucket = self.buckets[i]
        bucket[0] += 1
        bucket[1] += delta
        if not stable:
            self.finish_static(t)
        if localized and self.local_start is None:
            self.local_start = t
        elif not localized:
            self.finish_local(t)
        if not factor or self.motion and (self.motion[-1][1] - 1) * (factor - 1) < 0:
            self.finish_motion()
        if factor:
            self.motion.append((t, factor))
        if (
            delta >= 24
            and delta >= 1.55 * self.previous_delta
            and (not self.changes or t - self.changes[-1].time >= 0.35)
        ):
            self.changes.append(Change(time=t, delta=round(delta, 2), abrupt=delta >= 55))
            bucket[2] += 1
            self.after_change = t
        self.previous_delta = delta
        intro = rel < min(12, self.clip.length)
        after = self.after_change is not None and t - self.after_change >= 0.32
        if after:
            self.after_change = None
        key = (
            ("intro", int(rel * 2))
            if intro
            else ("body", int(rel / self.clip.length * max(12, self.limit * 6)))
        )
        priority = (2 if intro else 0) + (3 if after else min(1, delta / 35))
        reason = "После изменения" if after else "Начало отрезка" if intro else "Обзор по времени"
        if key not in self.candidates or priority > self.candidates[key].priority:
            self.candidates[key] = Candidate(t, signature, priority, reason)

    def consume(self, batch):
        for i in range(0, len(batch), FRAME):
            self.add(*self.features.compare(batch[i : i + FRAME]))

    def result(self):
        if not self.n or self.clip.length - self.n / self.fps > max(1 / self.fps, 0.5):
            raise LocalError("Видеоряд прерывается до конца выбранного отрезка.")
        self.finish_static(self.clip.end)
        self.finish_local(self.clip.end)
        self.finish_motion()
        times = [self.clip.start, *(c.time for c in self.changes), self.clip.end]
        scenes = [Span(start=a, end=b) for a, b in pairwise(times)]
        lengths = [s.length for s in scenes]
        size = self.clip.length / len(self.buckets)
        distribution = [
            Density(
                start=self.clip.start + i * size,
                end=min(self.clip.end, self.clip.start + (i + 1) * size),
                changes=changes,
                mean_delta=round(total / max(n, 1), 2),
            )
            for i, (n, total, changes) in enumerate(self.buckets)
        ]
        return Scenes(
            method="FFmpeg + OpenCV" if self.features.cv else "FFmpeg",
            fps=round(self.fps, 5),
            sampled=self.n,
            frames=select_frames(list(self.candidates.values()), self.clip, self.limit),
            changes=self.changes,
            static=self.static,
            zooms=self.zooms,
            localized_motion=self.local_runs,
            scenes=scenes,
            mean=round(statistics.mean(lengths), 3),
            median=round(statistics.median(lengths), 3),
            longest=sorted(scenes, key=lambda s: -s.length)[:3],
            distribution=distribution,
        )


async def scan(
    path: Path, info: MediaInfo, clip: Span, limits: Limits, free_mib=None, progress=None
):
    fps = min(limits.scene_fps, info.fps or limits.scene_fps, MAX_FRAMES / clip.length)
    scanner = await asyncio.to_thread(
        Scanner, clip, fps, frame_limit(clip.length, limits, free_mib)
    )
    vf = f"fps={fps:.10f}:start_time=0:round=up,scale={WIDTH}:{HEIGHT}:flags=area"
    args = command(
        "ffmpeg",
        *source(path, clip.start),
        "-map",
        f"0:{info.video_index}",
        "-t",
        clip.length,
        "-vf",
        vf,
        "-pix_fmt",
        "bgr24",
        "-threads",
        2,
        "-f",
        "rawvideo",
        "pipe:1",
    )
    target = max(1, math.ceil(fps * clip.length))
    try:
        async with launch(args) as process:
            while True:
                try:
                    batch = await asyncio.wait_for(
                        process.stdout.readexactly(FRAME * 8), timeout=60
                    )
                except asyncio.IncompleteReadError as error:
                    batch = error.partial
                if len(batch) % FRAME or scanner.n > MAX_FRAMES + 8:
                    raise LocalError("Не удалось прочитать выборку кадров.")
                if batch:
                    await asyncio.to_thread(scanner.consume, batch)
                    if progress:
                        progress.step("Изменения кадра", min(target, scanner.n), target)
                if len(batch) < FRAME * 8:
                    break
            if await asyncio.wait_for(process.wait(), timeout=10):
                raise LocalError("Декодер не завершил анализ видеоряда.")
    except TimeoutError:
        raise LocalError("Истекло время ожидания кадров.") from None
    return await asyncio.to_thread(scanner.result)


async def extract(path: Path, info: MediaInfo, time: float, edge: int):
    # FFmpeg применяет матрицу поворота. Сохраняем отображаемые пропорции,
    # не увеличиваем исходное разрешение и не создаём файлов с кадрами.
    a, b = map(int, info.aspect.split(":"))
    longest = min(max(info.width, info.height), edge)
    width = max(2, round(longest * a / max(a, b)))
    height = max(2, round(longest * b / max(a, b)))
    data = await output(
        command(
            "ffmpeg",
            *source(path, time),
            "-map",
            f"0:{info.video_index}",
            "-frames:v",
            1,
            "-vf",
            f"scale={width}:{height}:flags=lanczos,setsar=1",
            "-q:v",
            3,
            "-c:v",
            "mjpeg",
            "-f",
            "image2pipe",
            "pipe:1",
        ),
        limit=2 * 1024 * 1024,
    )
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise LocalError("Не удалось извлечь изображение.")
    return data

"""Оценка исходных каналов до сведения в моно. Тишина и паузы в речи — разные наблюдения."""

import asyncio
import math
from collections import deque
from pathlib import Path
from statistics import median

from ..domain import Model
from ..local.ollama import LocalError
from .options import Span
from .probe import MediaInfo, number
from .process import command, launch, source

MAX_EVENTS = 2000
ACTIVE_FLOOR = -48
STATS = (
    "astats=metadata=1:reset=1:measure_perchannel=none:"
    "measure_overall=Peak_level+RMS_level+Peak_count+Number_of_samples"
)


class Jump(Model):
    time: float
    from_db: float
    to_db: float


class Audio(Model):
    duration: float
    lufs: float | None
    peak_db: float | None
    rms_db: float | None
    silent: bool
    quiet: list[Span]
    clipping: list[Span]
    jumps: list[Jump]
    envelope: list[float | None]
    limited: bool


def db(power):
    return round(10 * math.log10(power), 2) if power > 0 else None


class Levels:
    def __init__(self, clip: Span, rate: int):
        self.clip, self.rate = clip, rate
        self.samples = 0
        self.power = 0.0
        self.lufs = self.peak = None
        self.silence = self.over = None
        self.quiet: list[Span] = []
        self.clipping: list[Span] = []
        self.jumps: list[Jump] = []
        self.history = deque(maxlen=3)
        self.before = None
        self.window = []
        self.envelope = [[0.0, 0.0] for _ in range(min(120, max(1, math.ceil(clip.length * 2))))]
        self.limited = False

    def append(self, collection, value):
        if len(collection) < MAX_EVENTS:
            collection.append(value)
        else:
            self.limited = True

    def boundaries(self, time, quiet, clipped):
        if quiet and self.silence is None:
            self.silence = time
        if not quiet and self.silence is not None:
            if time - self.silence >= 1.5 - 1e-6:
                self.append(self.quiet, Span(start=self.silence, end=time))
            self.silence = None
        if clipped and self.over is None:
            self.over = time
        if not clipped and self.over is not None:
            if time > self.over:
                self.append(self.clipping, Span(start=self.over, end=time))
            self.over = None

    def compare_groups(self):
        if self.history and self.before is not None:
            level = round(median(v for _, v in self.history), 2)
            if abs(level - self.before) >= 9:
                self.append(
                    self.jumps, Jump(time=self.history[0][0], from_db=self.before, to_db=level)
                )
        self.before = None

    def check_window(self):
        active = [(t, value) for t, value in self.window if value > 10 ** (ACTIVE_FLOOR / 10)]
        if len(active) >= 4:
            time = active[0][0]
            level = db(sum(v for _, v in active) / len(active))
            if self.history:
                prev, old = self.history[-1]
                if time - prev >= 2.4:
                    self.compare_groups()
                    if time - prev <= 12:
                        self.before = round(median(v for _, v in self.history), 2)
                    self.history.clear()
                elif self.before is None and abs(level - old) >= 9:
                    self.append(self.jumps, Jump(time=time, from_db=old, to_db=level))
            self.history.append((time, level))
            if len(self.history) == 3:
                self.compare_groups()
        self.window = []

    def frame(self, values: dict[bytes, bytes]):
        count = number(values.get(b"Number_of_samples"))
        if not count or not 0 < count <= self.rate or b"RMS_level" not in values:
            raise LocalError("Некорректные измерения аудиодорожки.")
        rel = self.samples / self.rate
        if rel >= self.clip.length:
            return
        time = round(self.clip.start + rel, 5)
        rms = number(values[b"RMS_level"])
        peak = number(values.get(b"Peak_level"))
        hits = number(values.get(b"Peak_count")) or 0
        integrated = number(values.get(b"I"))
        if integrated is not None and -70 < integrated < 100:
            self.lufs = round(integrated, 2)
        if peak is not None:
            self.peak = peak if self.peak is None else max(self.peak, peak)
        power = 10 ** (min(rms, 100) / 10) if rms is not None else 0
        self.power += power * count
        self.samples += count
        bucket = self.envelope[
            min(len(self.envelope) - 1, int(len(self.envelope) * rel / self.clip.length))
        ]
        bucket[0] += power * count
        bucket[1] += count
        clipped = peak is not None and (peak > 0.2 or peak >= -0.05 and hits / count >= 0.005)
        self.boundaries(time, rms is None or rms <= ACTIVE_FLOOR, clipped)
        self.window.append((time, power))
        if len(self.window) == 10:
            self.check_window()

    def result(self):
        if not self.samples:
            raise LocalError("На этом отрезке нет декодируемого звука.")
        duration = min(self.samples / self.rate, self.clip.length)
        self.boundaries(min(self.clip.end, round(self.clip.start + duration, 5)), False, False)
        self.check_window()
        self.compare_groups()
        return Audio(
            duration=round(duration, 5),
            lufs=self.lufs,
            peak_db=round(self.peak, 2) if self.peak is not None else None,
            rms_db=db(self.power / self.samples),
            silent=self.power == 0,
            quiet=self.quiet,
            clipping=self.clipping,
            jumps=self.jumps,
            envelope=[db(total / max(count, 1)) for total, count in self.envelope],
            limited=self.limited,
        )


async def read_levels(reader, levels, progress):
    values = {}
    i = 0
    while line := await reader.readline():
        if len(line) > 512:
            raise LocalError("Некорректный ответ звукового фильтра.")
        if line.startswith(b"frame:"):
            if values:
                levels.frame(values)
                values = {}
            i += 1
            if i > levels.clip.length * 11 + 10:
                raise LocalError("Некорректная продолжительность аудио.")
            if not i % 100:
                if progress:
                    target = math.ceil(levels.clip.length)
                    progress.step("Громкость и тишина", min(target, i // 10), target)
                await asyncio.sleep(0)
        elif line.startswith((b"lavfi.astats.Overall.", b"lavfi.r128.I=")):
            name, _, value = line.strip().partition(b"=")
            values[name.split(b".")[-1]] = value
    if values:
        levels.frame(values)


async def measure(path: Path, info: MediaInfo, clip: Span, pcm: Path | None = None, progress=None):
    if not info.audio:
        return None
    rate = info.sample_rate
    if not rate or not 1000 <= rate <= 768000 or info.audio_index is None:
        raise LocalError("Не удалось определить формат звука.")
    for loudness in (True, False):
        # Резервный фильтр также отдаёт окна по 0,1 с, но без LUFS.
        split = "ebur128=metadata=1" if loudness else f"asetnsamples=n={rate // 10}:p=0"
        af = f"aresample=async=1:first_pts=0,atrim=duration={clip.length},ametadata=mode=delete,{split},{STATS},ametadata=mode=print:file=-"
        dest = ["-ar", 16000, "-ac", 1, "-f", "s16le", str(pcm)] if pcm else ["-f", "null", "-"]
        args = command(
            "ffmpeg",
            "-n",
            *source(path, clip.start),
            "-map",
            f"0:{info.audio_index}",
            "-map_metadata",
            -1,
            "-af",
            af,
            *dest,
        )
        levels = Levels(clip, rate)
        try:
            async with asyncio.timeout(max(45, clip.length * 0.6)):
                async with launch(args) as process:
                    await read_levels(process.stdout, levels, progress)
                    code = await process.wait()
        except TimeoutError:
            raise LocalError("Истекло время ожидания обработки звука.") from None
        if not code:
            return levels.result()
        if not loudness or levels.samples or (pcm and pcm.exists()):
            break
    raise LocalError("Не удалось обработать аудиодорожку. Проверьте кодек и свободное место.")

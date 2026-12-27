"""Метки Faster-Whisper с ограниченным потоком данных и освобождением модели после файла."""

import asyncio
import hashlib
import json
import math
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from ..domain import Model
from ..local.ollama import LocalError
from ..local.resources import Limits
from .options import Span
from .process import launch
from .tools import FILES, has_model, model_path, version

Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Device = Literal["cpu", "cuda"]


class Word(Span):
    text: str = Field(min_length=1, max_length=256)
    probability: Probability
    attached: bool = False


class Segment(Span):
    text: str = Field(min_length=1, max_length=5000)
    language: str = Field(pattern="^[a-z]{2,3}$")
    language_probability: Probability
    avg_logprob: float = Field(allow_inf_nan=False)
    no_speech_probability: Probability
    words: list[Word] = Field(max_length=1024)


class Transcript(Model):
    model: str
    engine: str
    device: Device
    language: str | None
    language_probability: Probability | None
    word_probability: Probability | None
    segments: list[Segment]
    partial: bool = False


@lru_cache(maxsize=12)
def checksum(path: Path, mtime: int, size: int):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def speech_id(name: str) -> str | None:
    build = version("faster-whisper")
    if not build or not has_model(name):
        return None
    parts = []
    for filename in FILES:
        path = model_path(name) / filename
        stats = path.stat()
        parts.append(checksum(path, stats.st_mtime_ns, stats.st_size))
    digest = hashlib.sha256("".join(parts).encode()).hexdigest()
    return f"faster-whisper/{build}/ct2-{version('ctranslate2')}/{name}@{digest}"


def device_for(model: str, gpu: dict | None) -> Device:
    if (
        gpu
        and (gpu.get("free_mib") or 0) >= (1600 if model == "base" else 2400)
        and (gpu.get("percent") or 0) < 90
        and (gpu.get("temperature") or 0) < 78
    ):
        return "cuda"
    return "cpu"


def bounds(raw, clip: Span):
    start, end = raw["start"], raw["end"]
    if (
        not math.isfinite(start)
        or not math.isfinite(end)
        or start < 0
        or start >= end
        or end > clip.length + 0.12
    ):
        return None
    a = max(clip.start, round(start + clip.start, 5))
    b = min(clip.end, round(end + clip.start, 5))
    return (a, b) if a < b else None


def normalized(raw, clip: Span):
    span = bounds(raw, clip)
    text = " ".join(raw["text"].split())
    if not span or not text or re.search(r"[\x00-\x08\x0e-\x1f]", text):
        return None
    if raw["no_speech_probability"] > 0.75 and raw["avg_logprob"] < -1:
        return None
    words = []
    for word in raw["words"]:
        times = bounds(word, clip)
        label = word["text"].strip()
        if not times or not label or not span[0] <= times[0] < times[1] <= span[1]:
            continue
        if words and times[0] < words[-1].end:
            continue
        words.append(
            Word(
                start=times[0],
                end=times[1],
                text=label,
                probability=word["probability"],
                attached=bool(words) and not word["text"][0].isspace(),
            )
        )
    return Segment.model_validate(
        {**raw, "start": span[0], "end": span[1], "text": text, "words": words}
    )


def summarize(segments: list[Segment], model: str, device: Device, partial=False):
    languages = {}
    for s in segments:
        languages[s.language] = languages.get(s.language, 0) + s.length
    lang = max(languages, key=languages.get) if languages else None
    probs = [w.probability for s in segments for w in s.words]
    return Transcript(
        model=model,
        engine=version("faster-whisper") or "—",
        device=device,
        language=lang,
        language_probability=round(
            sum(s.language_probability * s.length for s in segments if s.language == lang)
            / languages[lang],
            4,
        )
        if lang
        else None,
        word_probability=round(sum(probs) / len(probs), 4) if probs else None,
        segments=segments,
        partial=partial,
    )


async def decode(pcm: Path, clip: Span, limits: Limits, device: Device, progress):
    args = [
        sys.executable,
        "-m",
        "backend.media.speech_worker",
        str(pcm.resolve()),
        limits.speech_model,
        device,
        str(limits.threads),
        str(limits.beam),
    ]
    segments = []
    processed = 0
    duration = pcm.stat().st_size / 32000
    if not 0 < duration <= clip.length + 0.1:
        raise LocalError("Не удалось проверить звуковой фрагмент.")
    stage = f"Распознавание речи · {device.upper()}"
    if progress:
        progress.step(stage)
    total = math.ceil(duration)
    partial = False
    try:
        async with launch(args) as process:
            while line := await asyncio.wait_for(process.stdout.readline(), timeout=600):
                if len(line) > 262144 or len(segments) >= 100000:
                    raise LocalError("Лимит объёма расшифровки. Выберите более короткий отрезок.")
                raw = json.loads(line)
                if "processed" in raw:
                    processed = float(raw["processed"])
                else:
                    item = normalized(raw, clip)
                    if item is None or segments and item.start < segments[-1].start:
                        partial = True
                        continue
                    segments.append(item)
                if progress:
                    known = max(processed, segments[-1].end - clip.start if segments else 0)
                    progress.step(stage, min(int(known), total), total)
            code = await asyncio.wait_for(process.wait(), timeout=15)
    except (
        TimeoutError,
        TypeError,
        AttributeError,
        ValueError,
        KeyError,
        OverflowError,
    ):
        raise LocalError("Не удалось проверить ответ распознавания речи.") from None
    if code or abs(processed - duration) > 0.1:
        if not segments:
            raise LocalError("Модель речи не завершила обработку.")
        partial = True
    return summarize(segments, limits.speech_model, device, partial)


async def transcribe(pcm: Path, clip: Span, limits: Limits, gpu: dict | None, progress=None):
    model = limits.speech_model
    if not has_model(model) or not version("faster-whisper"):
        raise LocalError(
            f"Для речи требуется Faster-Whisper и модель {model}. Установите набор -Media."
        )
    if device_for(model, gpu) == "cuda":
        try:
            return await decode(pcm, clip, limits, "cuda", progress)
        except LocalError:
            if progress:
                progress.notice("Не удалось запустить распознавание на GPU. Одна попытка на CPU.")
    elif progress:
        progress.notice(
            "Для речи выбран CPU. Нет свободного совместимого GPU с достаточным запасом памяти."
        )
    return await decode(pcm, clip, limits, "cpu", progress)

import json
import math
from fractions import Fraction
from pathlib import Path
from typing import Literal

from ..domain import Model
from ..local.ollama import LocalError
from .process import INPUT_FLAGS, command, output, source

FIELDS = (
    "stream=index,codec_type,codec_name,width,height,sample_aspect_ratio,avg_frame_rate,r_frame_rate,"
    "duration,start_time,sample_rate,channels:stream_disposition=attached_pic:"
    "stream_side_data=rotation:format=format_name,duration,start_time"
)


class MediaInfo(Model):
    duration: float
    width: int
    height: int
    rotation: int
    aspect: str
    orientation: Literal["horizontal", "vertical", "square"]
    fps: float | None
    video_codec: str
    video_index: int
    audio: bool
    audio_index: int | None
    audio_codec: str | None
    channels: int | None
    sample_rate: int | None
    audio_offset: float | None
    container: str
    size: int


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def ratio(value):
    if not value or len(str(value)) > 32:
        return None
    try:
        f = Fraction(str(value).replace(":", "/"))
        if 0 < f <= 1000:
            return f
    except (ValueError, ZeroDivisionError):
        pass
    return None


def parse(raw: dict, size: int, suffix: str) -> MediaInfo:
    if suffix not in {".mp4", ".mov", ".webm", ".mkv"}:
        raise LocalError("Этот контейнер не поддерживается.")
    try:
        container = raw["format"]["format_name"].split(",")
        if ("mov" if suffix in (".mp4", ".mov") else "matroska") not in container:
            raise LocalError("Контейнер не соответствует расширению файла.")
        video = next(
            s
            for s in raw["streams"]
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        )
        audio = next((s for s in raw["streams"] if s["codec_type"] == "audio"), None)
        duration = number(video.get("duration")) or number(raw["format"].get("duration"))
        if duration is None or not 0 < duration <= 604800:
            raise LocalError("Не удалось подтвердить длительность видео.")
        w, h = int(video["width"]), int(video["height"])
        if not 0 < w <= 16384 or not 0 < h <= 16384 or w * h > 40_000_000:
            raise LocalError("Для локальной обработки нужен кадр до 40 мегапикселей.")
        aspect = Fraction(w, h) * (ratio(video.get("sample_aspect_ratio")) or 1)
        rotation = next(
            (
                int(side["rotation"]) % 360
                for side in video.get("side_data_list", [])
                if "rotation" in side
            ),
            0,
        )
        if rotation in (90, 270):
            w, h = h, w
            aspect = 1 / aspect
        rate = ratio(video.get("avg_frame_rate")) or ratio(video.get("r_frame_rate"))
        start = number(raw["format"].get("start_time")) or 0
        audio_start = number(audio.get("start_time")) if audio else None
        return MediaInfo(
            duration=duration,
            width=w,
            height=h,
            rotation=rotation,
            aspect=f"{aspect.numerator}:{aspect.denominator}",
            orientation="horizontal" if aspect > 1 else "vertical" if aspect < 1 else "square",
            fps=round(float(rate), 4) if rate else None,
            video_codec=video["codec_name"],
            video_index=video["index"],
            audio=audio is not None,
            audio_index=audio["index"] if audio else None,
            audio_codec=audio.get("codec_name") if audio else None,
            channels=audio.get("channels") if audio else None,
            sample_rate=audio.get("sample_rate") if audio else None,
            audio_offset=round(audio_start - start, 5) if audio_start is not None else None,
            container=suffix[1:].upper(),
            size=size,
        )
    except (
        KeyError,
        StopIteration,
        AttributeError,
        ValueError,
        TypeError,
        OverflowError,
        IndexError,
    ):
        raise LocalError("Не удалось прочитать видеодорожку и её параметры.") from None


async def inspect_file(path: Path) -> MediaInfo:
    details = await output(
        command("ffprobe", *INPUT_FLAGS, "-show_entries", FIELDS, "-of", "json", "-i", path)
    )
    try:
        raw = json.loads(details)
    except (ValueError, RecursionError):
        raise LocalError("Некорректный ответ FFprobe.") from None
    info = parse(raw, path.stat().st_size, path.suffix)
    # Сам факт наличия дорожки в контейнере не подтверждает работу декодера.
    pixel = await output(
        command(
            "ffmpeg",
            *source(path),
            "-map",
            f"0:{info.video_index}",
            "-frames:v",
            1,
            "-vf",
            "scale=1:1",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ),
        limit=3,
    )
    if len(pixel) != 3:
        raise LocalError("Видеодорожка не содержит декодируемых кадров.")
    return info

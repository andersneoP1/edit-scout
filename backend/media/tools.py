"""Поиск необязательных инструментов без загрузки моделей, GPU и тяжёлых модулей."""

import os
import shutil
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / ".runtime"
BIN = RUNTIME / "tools" / "ffmpeg"
MODELS = RUNTIME / "models"
FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")


def executable(tool: str) -> str | None:
    if tool not in ("ffmpeg", "ffprobe"):
        raise ValueError("Неизвестный инструмент")
    candidate = BIN / (tool + (".exe" if os.name == "nt" else ""))
    return str(candidate) if candidate.is_file() else shutil.which(tool)


def model_path(name: str) -> Path:
    if name not in ("small", "base"):
        raise ValueError("Неизвестная модель")
    return MODELS / ("faster-whisper-" + name)


def has_model(name: str) -> bool:
    folder = model_path(name)
    return all((folder / f).is_file() and (folder / f).stat().st_size > 0 for f in FILES)


def version(package):
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


def available():
    return {
        "ffmpeg": bool(executable("ffmpeg")),
        "ffprobe": bool(executable("ffprobe")),
        "opencv": version("opencv-python-headless"),
        "numpy": version("numpy"),
        "whisper": version("faster-whisper"),
        "ctranslate": version("ctranslate2"),
        "models": [name for name in ("base", "small") if has_model(name)],
    }

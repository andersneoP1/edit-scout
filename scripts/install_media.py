"""Явная установка локальных инструментов. Из приложения этот модуль не вызывается."""

import argparse
import hashlib
import os
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from backend.media.tools import BIN, FILES, RUNTIME, available, model_path

FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip"
FFMPEG_SHA = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
SHARED = {
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}
REVISIONS = {
    "base": "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
    "small": "536b0662742c02347bc0e980a01041f333bce120",
}
DIGESTS = {
    "base": {
        "config.json": "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a",
        "model.bin": "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
        **SHARED,
    },
    "small": {
        "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
        "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
        **SHARED,
    },
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(url: str, path: Path, expected: str):
    if path.exists():
        if digest(path) != expected:
            raise SystemExit(f"Сумма существующего файла {path.name} не совпала. Файл сохранён.")
        return
    if shutil.disk_usage(path.parent).free < 2 * 1024**3:
        raise SystemExit("Для установки нужно не менее 2 ГиБ свободного места.")
    print("Загрузка", path.name, flush=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        temp = Path(staging) / "download.part"
        for attempt in range(2):
            try:
                with urllib.request.urlopen(url, timeout=90) as source, temp.open("wb") as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)
                if digest(temp) != expected:
                    raise SystemExit(f"Ошибка проверки SHA-256 файла {path.name}.")
                temp.rename(path)
                return
            except (OSError, urllib.error.URLError):
                if attempt:
                    raise SystemExit(
                        f"Не удалось загрузить {path.name}. Проверьте сеть и место на диске."
                    ) from None


def install_windows():
    if os.name != "nt":
        raise SystemExit("Установите ffmpeg и ffprobe из репозитория вашей ОС.")
    BIN.mkdir(parents=True, exist_ok=True)
    if all((BIN / name).is_file() for name in ("ffmpeg.exe", "ffprobe.exe")):
        return
    with tempfile.TemporaryDirectory(dir=BIN) as directory:
        package = Path(directory) / "ffmpeg.zip"
        download(FFMPEG_URL, package, FFMPEG_SHA)
        with zipfile.ZipFile(package) as archive:
            for name in ("ffmpeg.exe", "ffprobe.exe"):
                dest = BIN / name
                if dest.exists():
                    continue
                member = next(item for item in archive.namelist() if item.endswith("/bin/" + name))
                temp = package.with_name(name)
                with archive.open(member) as source, temp.open("xb") as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)
                temp.rename(dest)


def install_model(name: str):
    root = model_path(name)
    root.mkdir(parents=True, exist_ok=True)
    print("Faster-Whisper", name, flush=True)
    for filename in FILES:
        url = f"https://huggingface.co/Systran/faster-whisper-{name}/resolve/{REVISIONS[name]}/{filename}"
        download(url, root / filename, DIGESTS[name][filename])


if __name__ == "__main__":
    from scripts import utf8_console

    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", action="store_true")
    parser.add_argument("--models", nargs="+", choices=list(REVISIONS), default=[])
    args = parser.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    if args.ffmpeg:
        install_windows()
    for name in args.models:
        install_model(name)
    print(available())

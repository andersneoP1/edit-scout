"""Временная потоковая копия браузерного File. Имена владельца не участвуют в путях."""

import asyncio
import hashlib
import re
import shutil
import time
import unicodedata
from collections.abc import AsyncIterable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

from ..local.ollama import LocalError
from ..local.settings import LocalStore
from .probe import MediaInfo, inspect_file
from .tools import RUNTIME

SUFFIXES = {".mp4", ".mov", ".webm", ".mkv"}
OWNED_SUFFIXES = SUFFIXES | {".pcm"}
TTL = 3600
KEEP_FREE = 128 * 1024**2
BLOCK = 1024**2


@dataclass
class Upload:
    token: str
    name: str
    path: Path
    digest: str
    info: MediaInfo
    expires: float
    reserved: bool = False

    def public(self):
        return {
            "token": self.token,
            "name": self.name,
            "digest": self.digest,
            "info": self.info,
            "expires": self.expires,
        }


def safe_name(filename: str):
    try:
        value = unicodedata.normalize("NFC", unquote(filename, errors="strict")).strip()
    except UnicodeError:
        raise LocalError("Некорректное имя файла.") from None
    if (
        not 1 <= len(value) <= 255
        or any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in value)
        or re.search(r'[\\/:*?"<>|]', value)
    ):
        raise LocalError("Выберите файл на компьютере. Пути и ссылки недопустимы.")
    suffix = Path(value).suffix.lower()
    if suffix not in SUFFIXES:
        raise LocalError("Поддерживаются MP4, MOV, MKV и WebM.")
    return value, suffix


def check_header(data: bytes, suffix: str):
    movie = suffix in (".mp4", ".mov")
    valid = (
        (data[4:8] in {b"ftyp", b"moov", b"mdat", b"free", b"wide", b"skip", b"uuid"})
        if movie
        else data.startswith(b"\x1aE\xdf\xa3")
    )
    if not valid:
        raise LocalError("Файл повреждён или не соответствует выбранному контейнеру.")


def write_block(stream, hasher, block):
    stream.write(block)
    hasher.update(block)


async def copy_stream(chunks: AsyncIterable[bytes], path: Path, size: int):
    total = 0
    next_check = 16 * BLOCK
    hasher = hashlib.sha256()
    header = bytearray()
    with path.open("xb") as stream:
        async for chunk in chunks:
            if not chunk:
                continue
            total += len(chunk)
            if total > size:
                raise LocalError("Объём данных отличается от указанного размера.")
            if len(header) < 12:
                header.extend(chunk[: 12 - len(header)])
                if len(header) >= 12:
                    check_header(bytes(header), path.suffix)
            if total >= next_check:
                if shutil.disk_usage(path.parent).free < KEEP_FREE + len(chunk):
                    raise LocalError("Недостаточно свободного места для обработки.")
                next_check = total + 16 * BLOCK
            for start in range(0, len(chunk), BLOCK):
                block = memoryview(chunk)[start : start + BLOCK]
                task = asyncio.create_task(asyncio.to_thread(write_block, stream, hasher, block))
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    await task
                    raise
    if total != size or total < 12:
        raise LocalError("Загрузка прервалась или файл слишком короткий.")
    return hasher.hexdigest()


class Uploads:
    def __init__(self, store: LocalStore, base: Path = RUNTIME):
        self.store = store
        area = hashlib.sha256(str(store.path.resolve()).encode()).hexdigest()[:24]
        self.directory = base / "media" / area
        self.items: dict[str, Upload] = {}
        self.receiving: dict[str, int] = {}
        self.sweeper: asyncio.Task | None = None
        with self.store.transaction() as db:
            for token, suffix in db.all("uploads").items():
                if (
                    re.fullmatch("[a-f0-9]{32}", token)
                    and isinstance(suffix, str)
                    and suffix in OWNED_SUFFIXES
                ):
                    try:
                        (self.directory / (token + suffix)).unlink(missing_ok=True)
                    except OSError:
                        continue
                    db.delete("uploads", token)

    def start(self):
        self.sweeper = asyncio.create_task(self._expire())

    async def _expire(self):
        while True:
            await asyncio.sleep(60)
            self.sweep()

    def sweep(self, all_idle=False):
        for item in list(self.items.values()):
            if not item.reserved and (all_idle or item.expires <= time.time()):
                try:
                    self.remove(item)
                except OSError:
                    pass

    def remove(self, item: Upload):
        self._discard(item.token, item.path)
        self.items.pop(item.token, None)

    def _discard(self, token, path):
        if (
            not re.fullmatch("[a-f0-9]{32}", token)
            or path.parent != self.directory
            or path.stem != token
            or path.suffix not in OWNED_SUFFIXES
        ):
            raise LocalError("Недопустимая операция с временным файлом.")
        path.unlink(missing_ok=True)
        with self.store.transaction() as db:
            db.delete("uploads", token)

    @contextmanager
    def waveform(self, seconds: float):
        """32 000 байт/с для автономной модели. Никогда не заменяем существующий файл."""
        self.directory.mkdir(exist_ok=True, parents=True)
        token = uuid4().hex
        path = self.directory / (token + ".pcm")
        if (
            path.exists()
            or shutil.disk_usage(self.directory).free
            < KEEP_FREE + sum(self.receiving.values()) + int(seconds * 32000) + 65536
        ):
            yield None
            return
        with self.store.transaction() as db:
            db.put("uploads", token, ".pcm")
        try:
            yield path
        finally:
            self._discard(token, path)

    def get(self, token):
        self.sweep()
        item = self.items.get(token)
        if not item:
            raise LocalError("Временный файл недоступен. Выберите исходник заново.")
        if item.reserved:
            raise LocalError("Видео уже в очереди.")
        return item

    async def receive(self, chunks: AsyncIterable[bytes], filename: str, size: int):
        name, suffix = safe_name(filename)
        if size <= 0:
            raise LocalError("Выберите непустой файл с известным размером.")
        self.sweep()
        if len(self.items) + len(self.receiving) >= 12:
            raise LocalError("Сначала обработайте или уберите выбранные файлы.")
        token = uuid4().hex
        path = self.directory / (token + suffix)
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            if (
                size + sum(self.receiving.values()) + KEEP_FREE
                > shutil.disk_usage(self.directory).free
            ):
                raise LocalError("Недостаточно места. Освободите место для временной копии видео.")
            if path.exists():
                raise LocalError("Не удалось подготовить файл. Повторите выбор.")
            self.receiving[token] = size
            with self.store.transaction() as db:
                db.put("uploads", token, suffix)
            try:
                digest = await copy_stream(chunks, path, size)
                info = await inspect_file(path)
                item = Upload(token, name, path, digest, info, time.time() + TTL)
                self.items[token] = item
                return item
            finally:
                if token not in self.items:
                    self._discard(token, path)
        except OSError:
            raise LocalError(
                "Не удалось записать временный файл. Проверьте права и место."
            ) from None
        finally:
            self.receiving.pop(token, None)

    async def close(self):
        if self.sweeper:
            self.sweeper.cancel()
            await asyncio.gather(self.sweeper, return_exceptions=True)
        self.sweep(all_idle=True)

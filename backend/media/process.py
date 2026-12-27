"""Дочерние процессы с аргументами без shell, без сетевых протоколов и внешнего журнала."""

import asyncio
import os
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

from ..local.ollama import LocalError
from .tools import ROOT, executable

ACTIVE: set[int] = set()
INPUT_FLAGS = (
    "-protocol_whitelist",
    "file",
    "-format_whitelist",
    "mov,matroska,webm",
    "-probesize",
    "33554432",
    "-analyzeduration",
    "15000000",
)
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def command(tool: str, *args):
    binary = executable(tool)
    if not binary:
        raise LocalError(f"Не найден {tool}. Выполните установку с параметром -Media.")
    return [
        binary,
        "-hide_banner",
        "-v",
        "error",
        *(["-nostdin"] if tool == "ffmpeg" else []),
        *map(str, args),
    ]


def source(path: Path, start: float = 0.0):
    return [
        *INPUT_FLAGS,
        *(["-ss", str(start)] if start > 0 else []),
        "-threads",
        "2",
        "-i",
        str(path),
    ]


def environment():
    allowed = {
        "systemroot",
        "windir",
        "comspec",
        "temp",
        "tmp",
        "path",
        "ld_library_path",
        "lang",
        "lc_all",
        "home",
        "userprofile",
        "localappdata",
        "appdata",
        "systemdrive",
        "programfiles",
    }
    env = {key: value for key, value in os.environ.items() if key.lower() in allowed}
    env.update(
        HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", PYTHONUTF8="1", PYTHONNOUSERSITE="1"
    )
    return env


async def _stop(process):
    if process.returncode is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
    # Дочитать остаток, иначе заполненный буфер pipe не даст завершить wait на Windows.
    await process.communicate()


@asynccontextmanager
async def launch(args, *, stderr=False):
    task = asyncio.create_task(
        asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE if stderr else asyncio.subprocess.DEVNULL,
            cwd=ROOT,
            env=environment(),
            creationflags=HIDDEN,
            limit=1024 * 1024,
        )
    )
    try:
        process = await asyncio.shield(task)
    except asyncio.CancelledError:
        process = await task
        await _stop(process)
        raise
    except (OSError, NotImplementedError):
        raise LocalError(
            "Не удалось запустить локальный инструмент. Проверьте установку."
        ) from None
    ACTIVE.add(process.pid)
    try:
        yield process
    finally:
        try:
            await _stop(process)
        finally:
            ACTIVE.discard(process.pid)


async def read_limited(reader, limit):
    data = bytearray()
    while chunk := await reader.read(65536):
        data.extend(chunk)
        if len(data) > limit:
            raise LocalError("Локальный инструмент вернул слишком много данных.")
    return bytes(data)


async def output(
    args, *, timeout=25, limit=1024 * 1024, failure="Файл повреждён или кодек не поддерживается."
):
    try:
        async with asyncio.timeout(timeout):
            async with launch(args) as process:
                data = await read_limited(process.stdout, limit)
                if await process.wait():
                    raise LocalError(failure)
                return data
    except TimeoutError:
        raise LocalError("Истекло время ожидания локального инструмента.") from None

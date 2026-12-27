"""Диагностика без загрузки модели и без вывода локальных путей."""

import asyncio
import subprocess

from backend.local.ollama import LocalError, OllamaProvider
from backend.local.resources import nvidia
from backend.local.settings import DEFAULT_MODEL
from backend.media.tools import available, executable


def tool_version(name):
    binary = executable(name)
    if binary:
        try:
            row = (
                subprocess.check_output(
                    [binary, "-version"],
                    timeout=5,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                .splitlines()[0]
                .split()
            )
            if row[:2] == [name.encode(), b"version"]:
                return row[2].decode("ascii", errors="replace")[:60]
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
    return "недоступен"


async def main():
    for name in ("ffmpeg", "ffprobe"):
        print(name, tool_version(name))
    tools = available()
    print(
        "OpenCV",
        tools["opencv"] or "—",
        "Faster-Whisper",
        tools["whisper"] or "—",
        "CTranslate2",
        tools["ctranslate"] or "—",
    )
    print("Модели речи", ", ".join(tools["models"]) or "—")
    print("NVIDIA", (nvidia() or {}).get("name", "—"))
    provider = OllamaProvider()
    try:
        state = await provider.inspect(DEFAULT_MODEL)
        print("Ollama", state["version"], "локальных моделей", len(state["models"]))
        print(DEFAULT_MODEL, "найдена" if state["selected"] else "не найдена")
    except LocalError as exc:
        print(str(exc))
    finally:
        await provider.close()


if __name__ == "__main__":
    from scripts import utf8_console

    utf8_console()
    asyncio.run(main())

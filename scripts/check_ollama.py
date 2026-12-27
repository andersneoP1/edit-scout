"""Явная проверка реальной локальной модели. Никаких данных из профиля."""

import argparse
import asyncio
import shutil
import subprocess
from time import perf_counter

from backend.local.diagnostics import diagnose
from backend.local.ollama import LocalError, OllamaProvider
from backend.local.settings import AISettings


def gpu():
    binary = shutil.which("nvidia-smi")
    if binary:
        try:
            raw = subprocess.check_output(
                [
                    binary,
                    "--query-gpu=memory.used,utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return tuple(map(int, raw.splitlines()[0].split(b",")))
        except (ValueError, OSError, IndexError, subprocess.SubprocessError):
            return None


async def main(repeats, context):
    settings = AISettings(enabled=True, context=context)
    provider = OllamaProvider()
    start = perf_counter()
    try:
        status = await provider.inspect(settings.model)
        print(
            "Ollama",
            status["version"],
            settings.model,
            "loaded",
            status["selected"].loaded if status["selected"] else None,
            "context",
            context,
        )
        for kind in ["text", "image"]:
            for _ in range(repeats):
                if perf_counter() - start > 240:
                    raise LocalError("Остановлено по ограничению времени.")
                samples = []
                task = asyncio.create_task(diagnose(provider, settings, kind))
                while not task.done():
                    reading = await asyncio.to_thread(gpu)
                    if reading:
                        samples.append(reading)
                        if reading[2] >= 82:
                            task.cancel()
                            await asyncio.gather(task, return_exceptions=True)
                            raise LocalError("Проверка остановлена по температуре.")
                    await asyncio.wait([task], timeout=0.45)
                result = await task
                print(
                    kind,
                    result.duration_ms,
                    "ms",
                    result.tokens,
                    "tokens",
                    "load_ms",
                    result.load_ms,
                    "peak MiB/%/C",
                    list(map(max, zip(*samples))),
                    result.output.model_dump(),
                    flush=True,
                )
        status = await provider.inspect(settings.model)
        loaded = status["selected"]
        if loaded:
            print(
                "active context",
                loaded.active_context,
                "size",
                loaded.used_bytes,
                "vram",
                loaded.vram_bytes,
            )
    except LocalError as exc:
        raise SystemExit(str(exc)) from None
    finally:
        await provider.close()


if __name__ == "__main__":
    from scripts import utf8_console

    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, choices=range(1, 6), default=2)
    parser.add_argument("--context", type=int, choices=(2048, 4096, 6144), default=4096)
    args = parser.parse_args()
    asyncio.run(main(args.repeats, args.context))

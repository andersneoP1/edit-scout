"""Реальная Ollama. Ввод ограничен синтетическим комплектом scripts.samples."""

import argparse
import asyncio
import re
import time

from backend.local.ollama import OllamaProvider
from backend.local.queue import Job, Progress
from backend.local.resources import PROFILES, ResourceMonitor
from backend.local.settings import AISettings
from backend.media.options import Span
from backend.media.probe import inspect_file
from backend.media.scenes import scan
from backend.media.tools import RUNTIME
from backend.media.vision import inspect_frames
from scripts import utf8_console


async def check(args):
    provider = OllamaProvider()
    try:
        monitor = ResourceMonitor()
        settings = AISettings(
            enabled=True, profile=args.profile, context=PROFILES[args.profile].context
        )
        status = await provider.inspect(settings.model)
        model = status["selected"]
        assert model and "vision" in model.capabilities
        print(model.name, "загружена", model.loaded, "контекст", settings.context, flush=True)
        for name in args.video:
            path = RUNTIME / "samples" / args.set / name
            info = await inspect_file(path)
            scenes = await scan(
                path, info, Span(start=0, end=info.duration), PROFILES[args.profile]
            )
            progress = Progress(Job("video", settings.profile), lambda _: None)
            start = time.monotonic()
            report = await inspect_frames(
                path, info, scenes.frames, settings, provider, monitor, progress
            )
            print(
                name,
                round(1000 * (time.monotonic() - start)),
                "мс, кадров",
                len(report.frames),
                "/",
                report.planned,
                "ошибок",
                report.failed,
                progress.job.notices,
                flush=True,
            )
            for frame in report.frames:
                print(
                    frame.time,
                    frame.duration_ms,
                    "мс",
                    frame.tokens,
                    "токенов",
                    frame.edge,
                    "px",
                    *(f.value for f in frame.findings.values()),
                    flush=True,
                )
            assert report.frames and not report.failed
    finally:
        await provider.close()


if __name__ == "__main__":
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=list(PROFILES), default="balanced")
    parser.add_argument("--set", default="coffee")
    parser.add_argument(
        "--video",
        nargs="+",
        choices=["coffee-30.mp4", "coffee-60.mp4", "coffee-180.mp4", "portrait.webm", "static.mov"],
        default=["coffee-30.mp4"],
    )
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", args.set):
        raise SystemExit("Неверное имя набора.")
    asyncio.run(check(args))

"""Автономная проверка распознавания на записях из scripts.samples."""

import argparse
import asyncio
import json
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil

from backend.local.resources import PROFILES, nvidia
from backend.local.settings import LocalStore
from backend.media.audio import measure
from backend.media.editorial import review
from backend.media.options import AnalysisOptions, Span
from backend.media.probe import inspect_file
from backend.media.process import ACTIVE
from backend.media.shorts import shortlist
from backend.media.speech import transcribe
from backend.media.tools import RUNTIME
from backend.media.uploads import Uploads
from scripts import utf8_console


def tokens(text):
    return re.findall(r"\w+", text.casefold().replace("ё", "е"))


def difference(ref, observed):
    """Редакционное расстояние в словах. Числительные не нормализуем."""
    row = list(range(len(observed) + 1))
    for i, expected in enumerate(ref, 1):
        previous, row = row, [i]
        for j, word in enumerate(observed):
            row.append(min(row[j] + 1, previous[j + 1] + 1, previous[j] + int(expected != word)))
    return row[-1]


async def cancellation(pcm, clip):
    task = asyncio.create_task(transcribe(pcm, clip, PROFILES["balanced"], None))
    async with asyncio.timeout(5):
        while not ACTIVE:
            if task.done():
                await task
                raise RuntimeError("Задание уже завершено.")
            await asyncio.sleep(0.02)
    await asyncio.sleep(0.8)
    own = []
    for pid in ACTIVE:
        child = psutil.Process(pid)
        own.extend([child, *child.children(recursive=True)])
    assert own
    t = time.monotonic()
    task.cancel()
    result = await asyncio.gather(task, return_exceptions=True)
    assert isinstance(result[0], asyncio.CancelledError)
    _, alive = await asyncio.to_thread(psutil.wait_procs, own, timeout=3)
    assert not alive and not ACTIVE
    print(
        "Отмена, мс",
        round(1000 * (time.monotonic() - t)),
        "процессов завершено",
        len(own),
        flush=True,
    )


async def check(args, registry):
    folder = RUNTIME / "samples" / args.set
    reference = json.loads((folder / "expected.json").read_text("utf8"))["speech"]
    for length in args.seconds:
        path = folder / f"coffee-{length}.mp4"
        info = await inspect_file(path)
        clip = Span(start=0, end=info.duration)
        ref = tokens(" ".join(r["text"] for r in reference if r["start"] < length))
        with registry.waveform(clip.length) as pcm:
            assert pcm
            sound = await measure(path, info, clip, pcm)
            if args.cancel:
                await cancellation(pcm, clip)
            for profile in args.profile:
                gpu = None if args.cpu else await asyncio.to_thread(nvidia)
                t = time.monotonic()
                result = await transcribe(pcm, clip, PROFILES[profile], gpu)
                duration = round(1000 * (time.monotonic() - t))
                words = [w for s in result.segments for w in s.words]
                assert result.language == "ru" and words
                assert all(
                    clip.start <= p.start < p.end <= clip.end for p in [*result.segments, *words]
                )
                source = " ".join(s.text for s in result.segments)
                text = tokens(source)
                lines, events = review(result, sound, clip)
                shorts = shortlist(lines, AnalysisOptions(), clip)
                for k, short in enumerate(shorts):
                    assert (
                        20 <= short.duration <= 90
                        and clip.start <= short.start < short.end <= clip.end
                    )
                    assert (
                        short.hook.startswith(short.title.removesuffix("…"))
                        and short.quote in source
                        and short.hook in short.quote
                        and short.summary in short.quote
                    )
                    assert not k or short.start >= shorts[k - 1].end
                print(
                    "Паузы",
                    sum(e.code == "speech_pause" for e in events),
                    "Shorts",
                    [(s.start, s.end) for s in shorts],
                )
                print(
                    length,
                    profile,
                    result.device,
                    result.model,
                    duration,
                    "мс",
                    len(result.segments),
                    "сегм.",
                    len(words),
                    "меток слов",
                    "ошибок / эталон",
                    difference(ref, text),
                    "/",
                    len(ref),
                    "язык",
                    result.language_probability,
                    "ср. вероятность слова",
                    result.word_probability,
                    flush=True,
                )
        assert not list(registry.directory.iterdir()) and not ACTIVE


def main():
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", default="coffee")
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--cancel", action="store_true")
    parser.add_argument("--seconds", nargs="+", choices=[30, 60, 180], type=int, default=[30])
    parser.add_argument("--profile", nargs="+", choices=list(PROFILES), default=["balanced"])
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", args.set):
        raise SystemExit("Неверное имя набора.")
    root = RUNTIME / "tests"
    root.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=root) as d:
        store = LocalStore(Path(d) / "check.db")
        try:
            asyncio.run(check(args, Uploads(store, Path(d))))
        finally:
            store.close()


if __name__ == "__main__":
    main()

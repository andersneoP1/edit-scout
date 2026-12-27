"""Отдельная проверка на синтетическом наборе из scripts.samples."""

import argparse
import asyncio
import hashlib
import json
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from backend.local.ollama import LocalError
from backend.local.resources import PROFILES
from backend.local.settings import LocalStore
from backend.media.audio import measure
from backend.media.options import Span
from backend.media.process import ACTIVE
from backend.media.scenes import extract, scan
from backend.media.tools import RUNTIME
from backend.media.uploads import Uploads
from scripts import utf8_console


async def stream(path):
    with path.open("rb") as f:
        while data := f.read(1024**2):
            yield data


async def check(folder, registry):
    ref = json.loads((folder / "expected.json").read_text("utf8"))
    for name in (
        "empty.mp4",
        "broken.mp4",
        "tiny.mp4",
        "static.mov",
        "cuts.mkv",
        "levels.mkv",
        "portrait.webm",
        "coffee-30.mp4",
        "coffee-60.mp4",
        "coffee-180.mp4",
    ):
        original = folder / name
        invalid = name in ("empty.mp4", "broken.mp4")
        begin = time.perf_counter()
        try:
            item = await registry.receive(stream(original), quote(name), original.stat().st_size)
        except LocalError:
            assert invalid
            print(name, "отклонён")
            continue
        assert not invalid
        ready = time.perf_counter()
        try:
            info = item.info
            assert info.audio == (
                name.startswith("coffee-") or name in ("levels.mkv", "portrait.webm")
            )
            assert (info.orientation == "vertical") == (name == "portrait.webm")
            clip = Span(start=0, end=info.duration)
            data = await scan(item.path, info, clip, PROFILES["balanced"])
            elapsed = round((time.perf_counter() - ready) * 1000)
            expected = []
            if name == "cuts.mkv":
                expected = ref["cuts_mkv"]
                part = await scan(item.path, info, Span(start=1.25, end=8.65), PROFILES["balanced"])
                assert [c.time for c in part.changes] == expected[:2]
            if name.startswith("coffee-") or name == "portrait.webm":
                expected = [
                    k + c
                    for k in range(0, round(info.duration), 30)
                    for c in ref["cuts_per_30s"]
                    if k + c
                ]
            assert [c.time for c in data.changes] == expected
            assert abs(sum(s.length for s in data.scenes) - info.duration) < 0.001
            if name == "static.mov":
                assert len(data.frames) == 1 and len(data.static) == 1
            assert 1 <= len(data.frames) <= 7
            for frame in data.frames:
                assert 0 <= frame.time < info.duration
                assert await extract(item.path, info, frame.time, 576)
            t0 = time.perf_counter()
            with registry.waveform(clip.length) as pcm:
                assert pcm
                sound = await measure(item.path, info, clip, pcm)
                if not info.audio:
                    assert not sound and not pcm.exists()
                else:
                    assert sound and not sound.silent and sound.lufs is not None
                    assert abs(pcm.stat().st_size / 32000 - clip.length) < 0.05
                    if name == "levels.mkv":
                        for span, (a, b) in zip(sound.quiet, ref["levels_silence"], strict=True):
                            assert abs(span.start - a) < 0.11 and abs(span.end - b) < 0.11
                        assert sound.clipping == [Span(start=10, end=12)] and len(sound.jumps) == 2
                    if name == "coffee-30.mp4":
                        assert sound.jumps and 15 <= sound.jumps[0].time <= 16
                        assert not sound.clipping
            print(
                name,
                info.duration,
                info.aspect,
                info.fps,
                info.audio_codec,
                "аудио, мс",
                round(1000 * (time.perf_counter() - t0)),
                "приём, мс",
                round((ready - begin) * 1000),
                "сцены, мс",
                elapsed,
                "смены",
                len(expected),
                "кадры",
                len(data.frames),
                "/",
                data.sampled,
                flush=True,
            )
        finally:
            registry.remove(item)
        with original.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == item.digest
        assert not list(registry.directory.iterdir()) and not ACTIVE


def main():
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", default="coffee")
    group = parser.parse_args().set
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", group):
        raise SystemExit("Неверное имя тестового набора.")
    tests = RUNTIME / "tests"
    tests.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=tests) as d:
        store = LocalStore(Path(d) / "test.db")
        try:
            asyncio.run(check(RUNTIME / "samples" / group, Uploads(store, Path(d))))
        finally:
            store.close()
    print("OK")


if __name__ == "__main__":
    main()

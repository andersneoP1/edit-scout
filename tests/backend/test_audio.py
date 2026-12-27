import asyncio
from types import SimpleNamespace

import pytest

from backend.local.ollama import LocalError
from backend.local.settings import LocalStore
from backend.media import uploads
from backend.media.audio import Levels, measure, read_levels
from backend.media.options import Span
from backend.media.probe import parse
from backend.media.uploads import Uploads

from .test_media_io import metadata


def feed(levels, rms, windows=10, peak=None, hits=1):
    for _ in range(windows):
        levels.frame(
            {
                b"RMS_level": rms,
                b"Number_of_samples": 1600,
                b"Peak_level": peak if peak is not None else rms,
                b"Peak_count": hits,
            }
        )


def test_levels_pause_jump_and_clipping_use_original_times():
    levels = Levels(Span(start=4, end=15), 16000)
    feed(levels, -24, 20)
    feed(levels, -27, 10)
    feed(levels, b"-inf", 20)
    feed(levels, -32, 10)
    feed(levels, -35, 20)
    feed(levels, -6, 10, peak=0, hits=100)
    feed(levels, -6, 20, peak=0, hits=1)
    data = levels.result()
    assert data.duration == 11 and data.lufs is None and not data.silent
    assert data.quiet == [Span(start=7, end=9)]
    assert data.clipping == [Span(start=12, end=13)]
    assert data.jumps[0].time == 9 and data.jumps[0].from_db == -24 and data.jumps[0].to_db == -35
    assert data.jumps[1].time == 12 and data.peak_db == 0
    assert -12 < data.rms_db < -11 and len(data.envelope) == 22


def test_full_silence_is_distinct_from_absent_audio_and_short_gaps():
    levels = Levels(Span(start=0, end=3), 16000)
    feed(levels, b"-inf", 30)
    silent = levels.result()
    assert silent.silent and silent.peak_db is None and silent.rms_db is None
    assert not silent.clipping and not silent.jumps and silent.quiet[0].length == 3
    levels = Levels(Span(start=0, end=1), 16000)
    feed(levels, -60, 9)
    feed(levels, -6, 1)
    assert not levels.result().quiet
    raw = metadata()
    raw["streams"].pop()
    assert asyncio.run(measure(None, parse(raw, 876, ".mp4"), levels.clip)) is None


def test_filter_parser_rejects_missing_measurements_and_ignores_tags():
    async def check():
        levels = Levels(Span(start=4, end=5), 16000)
        with pytest.raises(LocalError):
            levels.result()
        with pytest.raises(LocalError):
            levels.frame({})
        reader = asyncio.StreamReader()
        reader.feed_data(
            b"frame:0\nignored=-1\nlavfi.r128.I=-21.98\nlavfi.astats.Overall.RMS_level=-22\nlavfi.astats.Overall.Number_of_samples=1600\n"
        )
        reader.feed_eof()
        await read_levels(reader, levels, None)
        data = levels.result()
        assert data.duration == 0.1 and data.lufs == -21.98 and data.rms_db == -22

    asyncio.run(check())


def test_waveform_cleanup_even_when_cancelled_or_short_on_space(workdir, monkeypatch):
    store = LocalStore(workdir / "test.db")
    try:
        folder = Uploads(store, workdir)
        with pytest.raises(asyncio.CancelledError), folder.waveform(2) as path:
            assert path.suffix == ".pcm"
            path.write_bytes(b"data")
            raise asyncio.CancelledError
        assert not path.exists()
        with store.transaction() as db:
            assert not db.all("uploads")
        monkeypatch.setattr(
            uploads.shutil, "disk_usage", lambda _: SimpleNamespace(free=uploads.KEEP_FREE + 100)
        )
        with folder.waveform(5) as path:
            assert path is None
        assert not list(folder.directory.iterdir())
    finally:
        store.close()

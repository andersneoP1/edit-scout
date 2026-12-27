import asyncio

import pytest
from pydantic import ValidationError

from backend.local.ollama import LocalError
from backend.local.resources import PROFILES
from backend.media import scenes
from backend.media.options import AnalysisOptions, Span
from backend.media.scenes import Candidate, Scanner, frame_limit, select_frames


def test_local_clip_bounds_and_short_limits():
    assert AnalysisOptions().clip(0.08).end == 0.08
    assert AnalysisOptions(start=2, end=9).clip(10).length == 7
    for fields in (
        {"start": "1"},
        {"start": -1},
        {"end": float("nan")},
        {"end": 0},
        {"start": 10, "end": 10},
        {"depth": "remote"},
        {"profile": "other"},
        {"short_min": 95},
        {"short_max": 181},
        {"short_min": True},
    ):
        with pytest.raises(ValidationError):
            AnalysisOptions(**fields)
    for fields in ({"start": 5}, {"end": 5.2}, {"start": 4.98}):
        with pytest.raises(LocalError):
            AnalysisOptions(**fields).clip(5)


def test_deduplication_and_budget_prefers_intro():
    clip = Span(start=10, end=190)
    frames = [
        Candidate(t, bytes([v]) * 20, priority, "Проверка")
        for t, v, priority in [
            (10.5, 1, 1),
            (12, 100, 4),
            (13, 103, 4),
            (60, 1, 1),
            (90, 160, 2),
            (188, 225, 1),
        ]
    ]
    assert [f.time for f in select_frames(frames, clip, 8)] == [10.5, 13, 90, 188]
    assert select_frames(frames, clip, 2)[0].time == 10.5
    assert frame_limit(1, PROFILES["maximum"]) == 1
    assert frame_limit(180, PROFILES["maximum"], 200) == 3
    assert [frame_limit(300, m) for m in PROFILES.values()] == [3, 7, 14]


def test_scanner_measurements_pure_python_without_optional_libraries(monkeypatch):
    monkeypatch.setattr(
        scenes.Features,
        "__init__",
        lambda self: vars(self).update(cv=None, previous=None, anchor=None),
    )
    clip = Span(start=10, end=25)
    scanner = Scanner(clip, 2, 4)
    for color, duration in ((0, 2), (180, 3), (60, 10)):
        scanner.consume(bytes([color]) * scenes.FRAME * duration * 2)
    data = scanner.result()
    assert data.sampled == 30 and data.method == "FFmpeg"
    assert [c.time for c in data.changes] == [12, 15]
    assert [s.length for s in data.scenes] == [2, 3, 10]
    assert (data.mean, data.median, data.longest[0].length) == (5, 3, 10)
    assert sum(d.changes for d in data.distribution) == 2
    assert data.static == [Span(start=15, end=25)]
    assert len(data.frames) == 3


def test_gradual_change_is_not_a_series_of_cuts_and_possible_scale_is_bounded():
    scanner = Scanner(Span(start=0, end=6), 2, 3)
    for i in range(12):
        scanner.add(bytes([i * 10]), 10, False, 1.04 if 2 <= i <= 5 else None)
    data = scanner.result()
    assert not data.changes and not data.static
    assert len(data.zooms) == 1 and data.zooms[0].factor == 1.17
    assert data.zooms[0].start == 0.5 and data.zooms[0].end == 2.5


def test_missing_frames_and_invalid_jpeg(monkeypatch):
    with pytest.raises(LocalError):
        Scanner(Span(start=0, end=1), 4, 1).result()

    async def broken(*args, **kwargs):
        return b""

    monkeypatch.setattr(scenes, "output", broken)
    monkeypatch.setattr(scenes, "command", lambda *args: args)
    from backend.media.probe import parse

    from .test_media_io import metadata

    with pytest.raises(LocalError):
        asyncio.run(scenes.extract("x", parse(metadata(), 42, ".mov"), 2, 576))

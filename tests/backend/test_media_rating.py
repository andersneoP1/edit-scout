from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.media.assessment import assess
from backend.media.audio import Audio
from backend.media.editorial import Sentence
from backend.media.options import AnalysisOptions, Span
from backend.media.probe import parse
from backend.media.rating import TITLES, Weights, aggregate, criterion
from backend.media.scenes import Scanner
from backend.media.technical import picture_scores, quiet_holds, sound_score
from backend.media.vision import Vision, infer_inserts
from backend.media.visual_scores import visual_scores

from .test_media_io import metadata
from .test_vision import frame


def rows(values):
    return [
        criterion(
            key, "Источник", "Факт", "Основание", score=values.get(key), confidence=80, coverage=90
        )
        for key in TITLES
    ]


def test_local_weight_validation_and_deterministic_aggregation():
    assert len(TITLES) == 14 and sum(Weights().model_dump().values()) == 100
    for invalid in (
        dict.fromkeys(TITLES, 0),
        {"sound": True},
        {"age": 11},
        {"pace": 101},
        {"color": -1},
        {"zoom": "1"},
    ):
        with pytest.raises(ValidationError):
            Weights(**invalid)
    values = dict.fromkeys(TITLES, 80)
    values["sound"] = 0
    result = aggregate(rows(values), Weights())
    assert (result.overall, result.coverage, result.confidence) == (69, 90, 80)
    assert result == aggregate(list(reversed(rows(values))), Weights())
    assert aggregate(rows(values), Weights(sound=0)).overall == 80
    assert aggregate(rows(dict.fromkeys(TITLES, 0)), Weights()).overall == 0
    values["sound"] = None
    missing = aggregate(rows(values), Weights())
    assert missing.overall == 80 and missing.coverage == 77
    excluded = rows(values)
    sound = next(row for row in excluded if row.code == "sound")
    sound.applicable = False
    assert aggregate(excluded, Weights()).coverage == 90
    with pytest.raises(ValueError):
        aggregate(excluded[:-1], Weights())


def test_overall_requires_coverage_multiple_sources_and_no_dominant_criterion():
    weights = Weights()
    for keys in (
        (),
        ("sound",),
        ("pace", "sound", "pauses"),
        ("captions", "readability", "color", "composition", "consistency", "motion", "inserts"),
        ("captions", "inserts", "motion", "zoom"),
    ):
        assert aggregate(rows(dict.fromkeys(keys, 88)), weights).overall is None
    all_known = rows(dict.fromkeys(TITLES, 88))
    biased = Weights(**(dict.fromkeys(TITLES, 1) | {"sound": 100}))
    assert aggregate(all_known, biased).overall is None
    for row in all_known:
        row.confidence = 20
    assert aggregate(all_known, weights).overall is None
    assert aggregate(rows({}), weights).confidence is None


def test_missing_audio_unseen_effects_and_start_outside_window_are_not_zeros():
    raw = metadata()
    raw["streams"].pop()
    info = parse(raw, 100, ".mov")
    options = AnalysisOptions(start=1)
    result = assess(options, options.clip(info.duration), info, None, None, None, None, Weights())
    assert result.rating.overall is None and not result.shorts and not result.events
    data = {r.code: r for r in result.rating.criteria}
    assert all(c.score is None for c in data.values())
    assert data["opening"].applicable is False and data["sound"].applicable is False
    assert data["captions"].applicable is None and data["zoom"].applicable is None


def test_observed_silent_holds_and_clip_risks_but_no_cut_frequency_reward():
    clip = Span(start=0, end=30)
    info = parse(metadata(), 100, ".mp4")
    clear = Audio(
        duration=30,
        lufs=-20,
        peak_db=-2,
        rms_db=-24,
        silent=False,
        quiet=[],
        clipping=[],
        jumps=[],
        envelope=[],
        limited=False,
    )
    bad = clear.model_copy(
        update={
            "lufs": -5,
            "clipping": [Span(start=2, end=3)],
            "quiet": [Span(start=0, end=3), Span(start=7, end=10)],
        }
    )
    assert sound_score(info, clip, bad).score < sound_score(info, clip, clear).score
    assert list(quiet_holds([Span(start=1, end=9)], bad.quiet)) == [
        Span(start=1, end=3),
        Span(start=7, end=9),
    ]
    pace = []
    for period in (20, 8):
        scanner = Scanner(clip, 4, 3)
        for i in range(120):
            switch = i > 0 and i % period == 0
            scanner.add(bytes([i]), 100 if switch else 0, not switch, None)
        data = scanner.result()
        scores = {c.code: c for c in picture_scores(clip, data, clear)}
        pace.append(scores["pace"].score)
        assert scores["zoom"].score is None
    assert pace[0] == pace[1]


def test_visual_rules_use_sample_support_and_separate_graphics_from_motion():
    def compare(shot, regions=()):
        vision = Vision(model="Локальная", planned=len(shot), failed=0, frames=shot)
        infer_inserts(vision)
        return {
            r.code: r
            for r in visual_scores(
                vision,
                SimpleNamespace(localized_motion=regions),
                [Sentence(1, 20, "Совет дня.", 0.9)],
            )
        }

    shots = [frame(1), frame(6), frame(11)]
    plain = compare(shots)
    assert plain["readability"].score == 84 and plain["composition"].score == 82
    assert plain["color"].score is None and plain["consistency"].score == 82
    assert plain["captions"].score is None and plain["motion"].score is None
    region = [Span(start=0.5, end=8)]
    assert compare(shots, region)["motion"].score is not None
    for style in ("на подложке", "без подложки"):
        captions = compare([frame(1, subtitles=style), frame(6, subtitles=style)])
        assert captions["captions"].score == 78
    assert compare([frame(1, subtitles="мелкие")])["captions"].score is None
    assert compare([frame(1, text="мелкий"), frame(6, text="обрезан")])["readability"].score < 45
    real = {"scene": "человек крупно", "light": "ровный свет", "person": "по центру"}
    observed = compare([frame(0, **real), frame(3), frame(7, **real), frame(12), frame(16, **real)])
    assert observed["inserts"].score == 85 and observed["inserts"].confidence <= 30
    assert observed["color"].score == 82


def test_local_motion_requires_sustained_sequence():
    scanner = Scanner(Span(start=0, end=5), 4, 3)
    for i in range(20):
        scanner.add(bytes([i]), 8, False, None, localized=i == 1 or 4 <= i < 10)
    assert scanner.result().localized_motion == [Span(start=1, end=2.5)]

"""Сводка независимых измерений. Доступ к сети и файлам здесь не требуется."""

from ..domain import Model
from .audio import Audio
from .editorial import review
from .evidence import Event
from .language_scores import speech_scores
from .options import AnalysisOptions, Span
from .probe import MediaInfo
from .rating import Rating, Weights, aggregate
from .scenes import Scenes
from .shorts import Short, shortlist
from .speech import Transcript
from .technical import measured_events, picture_scores, sound_score
from .vision import Vision
from .visual_scores import visual_events, visual_scores


class Assessment(Model):
    rating: Rating
    events: list[Event]
    shorts: list[Short]


def assess(
    options: AnalysisOptions,
    clip: Span,
    info: MediaInfo,
    scenes: Scenes | None,
    audio: Audio | None,
    transcript: Transcript | None,
    vision: Vision | None,
    weights: Weights,
) -> Assessment:
    lines, notes = review(transcript, audio, clip) if transcript else ([], [])
    rows = [
        *picture_scores(clip, scenes, audio),
        sound_score(info, clip, audio),
        *speech_scores(info, clip, audio, transcript, lines, notes),
        *visual_scores(vision, scenes, lines),
    ]
    shorts = shortlist(lines, options, clip)
    events = [*notes, *measured_events(scenes, audio), *visual_events(vision)]
    for short in shorts:
        events.append(
            Event(
                code="short",
                category="idea",
                start=short.start,
                end=short.end,
                title="Shorts · " + short.title,
                observation=short.reason,
                action=short.visual,
                source="Faster-Whisper · непрерывная цитата",
                certainty="low" if short.needs_context else "medium",
            )
        )
    return Assessment(
        rating=aggregate(rows, weights),
        events=sorted(events, key=lambda e: (e.start, e.code)),
        shorts=shorts,
    )

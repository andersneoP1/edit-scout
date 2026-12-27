import asyncio
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.local.ollama import Inference, InferenceCancelled, LocalError, MemoryPressure
from backend.local.queue import Job, Progress
from backend.local.settings import AISettings
from backend.media import vision
from backend.media.scenes import FrameTime
from backend.media.vision import (
    Reading,
    Vision,
    VisualFrame,
    describe,
    infer_inserts,
    inspect_frames,
)


def slide(**changes):
    return Reading.model_validate(
        dict(
            {
                "scene": "слайд",
                "person": "не видно",
                "space": "между объектами",
                "layout": "уравновешено",
                "crop": "по центру",
                "light": "графический фон",
                "contrast": "выраженный",
                "palette": "тёплая",
                "text": "разборчив",
                "subtitles": "не видно",
                "graphics": "иллюстрация",
                "focus": "текст",
                "distraction": "не видно",
                "certainty": "высокая",
            },
            **changes,
        )
    )


def frame(t, **changes):
    return VisualFrame(
        time=t,
        reason="Обзор",
        edge=576,
        context=4096,
        duration_ms=2000,
        tokens=144,
        load_ms=0,
        findings=describe(slide(**changes), "Модель", "horizontal", 0.45),
    )


def test_visual_fields_cannot_identify_people_or_repeat_untrusted_text():
    with pytest.raises(ValidationError):
        slide(identity="Имя")
    with pytest.raises(ValidationError):
        slide(person="http://example.com")
    findings = describe(slide(), "Модель", "horizontal", 0.48)
    assert all(f.source and f.explanation and f.label and f.certainty for f in findings.values())
    assert "48%" in findings["crop"].explanation and findings["crop"].action
    assert findings["subtitles"].action is None
    assert describe(slide(), "Модель", "vertical", None)["crop"].source == "FFprobe"
    assert describe(slide(crop="уже вертикальный"), "X", "square", None)["crop"].value == "неясно"


def test_inserts_require_different_images_between_two_views_with_people():
    person = {"person": "слева", "scene": "человек крупно", "light": "ровный свет"}
    data = Vision(
        model="Модель",
        planned=3,
        failed=0,
        frames=[frame(0, **person), frame(5), frame(12, **person)],
    )
    infer_inserts(data)
    assert data.frames[1].findings["insert"].certainty == "low"
    assert "insert" not in data.frames[0].findings
    data.frames[1] = frame(6)
    data.frames[2].time = 50
    infer_inserts(data)
    assert "insert" not in data.frames[1].findings


def run(monkeypatch, replies, gpu=None):
    actual = []

    async def extract(path, info, t, edge):
        actual.append((t, edge))
        return b"jpeg"

    async def generate(settings, prompt, schema, **kwargs):
        assert schema == Reading and kwargs["image"] == b"jpeg"
        assert "личность" in prompt and "субтитры" in prompt
        response = replies.pop(0)
        if isinstance(response, Exception):
            raise response
        return Inference(response, 100, 128, 1)

    async def read():
        return {"gpu": gpu}

    monkeypatch.setattr(vision, "extract", extract)
    monkeypatch.setattr(vision, "crop_share", lambda _: None)
    progress = Progress(Job("video", "balanced"), lambda _: None)
    frames = [FrameTime(time=i * 5, reason="Обзор") for i in range(4)]
    result = asyncio.run(
        inspect_frames(
            None,
            SimpleNamespace(orientation="horizontal"),
            frames,
            AISettings(enabled=True),
            SimpleNamespace(generate=generate),
            SimpleNamespace(read=read),
            progress,
        )
    )
    return result, progress.job, actual


def test_pressure_retry_reduces_size_and_limits_batch(monkeypatch):
    result, job, actual = run(monkeypatch, [MemoryPressure("VRAM"), slide(), slide(), slide()])
    assert actual == [(0, 576), (0, 384), (5, 384), (10, 384)]
    assert job.notices and len(result.frames) == 3 and result.planned == 4
    assert result.frames[0].context == 2048
    result, job, actual = run(monkeypatch, [MemoryPressure("VRAM")], {"free_mib": 100})
    assert actual == [(0, 384)] and result.failed == 1 and not result.frames
    result, job, actual = run(monkeypatch, [], {"temperature": 78})
    assert job.notices and not actual and not result.frames


def test_stop_after_two_failed_frames_and_propagate_cancellation(monkeypatch):
    result, job, actual = run(
        monkeypatch, [slide(), LocalError("структура"), LocalError("таймаут")]
    )
    assert result.failed == 2 and len(result.frames) == 1 and len(actual) == 3
    assert len(job.notices) == 3
    with pytest.raises(InferenceCancelled):
        run(monkeypatch, [InferenceCancelled("отмена")])

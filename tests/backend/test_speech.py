import asyncio
import json
from contextlib import asynccontextmanager

import pytest

from backend.local.ollama import LocalError
from backend.local.resources import PROFILES
from backend.media import speech
from backend.media.options import Span


def record():
    return {
        "start": 0.2,
        "end": 2.5,
        "text": " Пример. ",
        "language": "ru",
        "language_probability": 0.9,
        "avg_logprob": -0.3,
        "no_speech_probability": 0.05,
        "words": [
            {"start": 0.2, "end": 2, "text": " Пример", "probability": 0.8},
            {"start": 2.01, "end": 2.5, "text": ".", "probability": 0.9},
            {"start": 3, "end": 3.1, "text": "неверно", "probability": 0.7},
        ],
    }


def test_normalize_and_preserve_source_times_without_inventing_words():
    clip = Span(start=15.1, end=18)
    data = record()
    s = speech.normalized(data, clip)
    assert (s.start, s.end, s.text) == (15.3, 17.6, "Пример.")
    assert len(s.words) == 2 and s.words[1].attached and s.words[1].end == s.end
    tr = speech.summarize([s], "base", "cpu")
    assert tr.language == "ru" and tr.language_probability == 0.9 and tr.word_probability == 0.85
    assert not speech.summarize([], "base", "cpu").language
    for invalid in (
        {"start": -1},
        {"end": 4},
        {"end": 0.2},
        {"text": " "},
        {"start": float("inf")},
        {"no_speech_probability": 0.9, "avg_logprob": -1.2},
    ):
        assert speech.normalized({**data, **invalid}, clip) is None


def test_limits_and_fallback_without_cuda(monkeypatch):
    gpu = {"free_mib": 2000, "percent": 2, "temperature": 42}
    assert speech.device_for("base", gpu) == "cuda"
    assert speech.device_for("small", gpu) == "cpu"
    for bad in (None, {}, {"percent": 90, "free_mib": 4096}, {"temperature": 81, "free_mib": 4096}):
        assert speech.device_for("base", bad) == "cpu"
    calls = []

    async def fake(pcm, clip, limits, device, progress):
        calls.append(device)
        if device == "cuda":
            raise LocalError("CUDA")
        return speech.summarize([], "base", device)

    monkeypatch.setattr(speech, "has_model", lambda _: True)
    monkeypatch.setattr(speech, "version", lambda _: "test")
    monkeypatch.setattr(speech, "decode", fake)
    result = asyncio.run(speech.transcribe(None, None, PROFILES["eco"], gpu))
    assert result.device == "cpu" and calls == ["cuda", "cpu"]
    monkeypatch.setattr(speech, "has_model", lambda _: False)
    with pytest.raises(LocalError):
        asyncio.run(speech.transcribe(None, None, PROFILES["eco"], gpu))
    assert len(calls) == 2


def test_decoder_preserves_partial_speech_and_cancel_does_not_restart(workdir, monkeypatch):
    path = workdir / "test.pcm"
    path.write_bytes(bytes(32000 * 3))
    clip = Span(start=10, end=13)

    class Proc:
        async def wait(self):
            return 1

    @asynccontextmanager
    async def launch(args):
        proc = Proc()
        proc.stdout = asyncio.StreamReader()
        proc.stdout.feed_data(json.dumps(record()).encode() + b"\n")
        proc.stdout.feed_eof()
        yield proc

    monkeypatch.setattr(speech, "launch", launch)
    result = asyncio.run(speech.decode(path, clip, PROFILES["eco"], "cpu", None))
    assert result.partial and len(result.segments) == 1
    calls = []

    async def cancelled(*args):
        calls.append(args[3])
        raise asyncio.CancelledError

    monkeypatch.setattr(speech, "version", lambda _: "test")
    monkeypatch.setattr(speech, "has_model", lambda _: True)
    monkeypatch.setattr(speech, "decode", cancelled)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(speech.transcribe(path, clip, PROFILES["eco"], {"free_mib": 4096}))
    assert calls == ["cuda"]


def test_model_identity_changes_on_new_model_file(workdir, monkeypatch):
    monkeypatch.setattr(speech, "version", lambda _: "test")
    monkeypatch.setattr(speech, "model_path", lambda _: workdir)
    monkeypatch.setattr(speech, "has_model", lambda _: True)
    for file in speech.FILES:
        (workdir / file).write_bytes(b"original")
    before = speech.speech_id("base")
    (workdir / "model.bin").write_bytes(b"new")
    assert before != speech.speech_id("base")

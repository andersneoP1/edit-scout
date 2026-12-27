import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx2 as http
import pytest
from pydantic import ValidationError

from backend.local.ollama import InferenceCancelled, LocalError, OllamaProvider
from backend.local.queries import (
    Candidate,
    QueryRequest,
    normalize,
    prompt_for,
    too_close,
    validate_idea,
)
from tests.ollama_stand import ollama_response

from .test_jobs import finished, instance
from .test_ollama import ENABLED, client

SPEC = QueryRequest(topic="Предпринимательство", exclude=["курсы", "быстрый доход"])


def proposed(text):
    return Candidate(
        text=text, topic="Бизнес", intent="Личный опыт", reason="Найти полезный рассказ"
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        "  ",
        "a" * 130,
        "Бизнес",
        "Курсы для предпринимателя",
        "Доход в 100 процентов",
        "Быстрый, доход без хлопот",
        "Как начать новый business 开始",
        "What to do next",
        "Ищу команду @owner",
        "Как я начал с example.com",
        "Разговор с риелтором о риелторах",
    ],
)
def test_bad_queries(value):
    assert validate_idea(proposed(value), SPEC, []) is None


def test_similar_and_language():
    first = normalize("  Всё, о Бизнесе!  ")
    assert first == "все о бизнесе" and too_close(first, "о бизнесе все")
    assert too_close("как я открыл свой магазин", "как я открыл свой магазин одежды")
    assert not too_close("как развивать магазин", "как продать магазин")
    assert not validate_idea(proposed("Всё о бизнесе"), SPEC, [first])
    variant = validate_idea(
        proposed("How to start a business"), SPEC.model_copy(update={"language": "en"}), []
    )
    assert variant and variant.topic == SPEC.topic
    with pytest.raises(ValidationError):
        QueryRequest.model_validate({"topic": "", "count": "3", "creator": "x"})


def test_english_query_with_russian_topic():
    spec = QueryRequest(topic="Фитнес", language="en")
    prompt = prompt_for(spec, 2, [], 2048)
    assert "English only" in prompt and spec.topic in prompt
    assert validate_idea(proposed("How to train at home"), spec, [])
    assert not validate_idea(proposed("How to train дома"), spec, [])
    assert not validate_idea(proposed("Как тренироваться дома"), spec, [])


def test_queries_only_use_explicit_data(workdir):
    calls = []

    def handler(request):
        if request.url.path == "/api/chat":
            calls.append(json.loads(request.content)["messages"][-1]["content"])
        return ollama_response(request)

    with client(workdir / "stand.sqlite", handler) as c:
        assert c.post("queries", json=SPEC.model_dump()).status_code == 409
        assert not calls
        c.put("settings", json=ENABLED.model_dump())
        with c.app.state.live.transaction() as db:
            db.put("reviews", "some", {"note": "private note"})
            db.put("clips", "some", {"title": "foreign title"})
        assert c.post("queries", json={"topic": "Спорт", "count": 26}).status_code == 422
        assert c.post("queries", json={"topic": "Спорт", "results": []}).status_code == 422
        data = c.post("queries", json=SPEC.model_dump()).json()
        assert len(data["items"]) == 5 and data["model"] == ENABLED.model
        original = [item["text"] for item in data["items"]]
        preview = c.post("queries", json=dict(SPEC.model_dump(), count=1, avoid=original)).json()
        assert len(preview["items"]) == 1 and preview["items"][0]["text"] not in original
        assert len(calls) == 2 and all(
            "private note" not in p and "foreign title" not in p for p in calls
        )
        assert c.app.state.quota.snapshot()["total"] == 0


def test_reject_exhausted_generation_and_retry_bound(workdir):
    calls = []

    def handler(request):
        if request.url.path == "/api/chat":
            calls.append(1)
            return http.Response(200, json={"done": True, "message": {"content": '{"items":[]}'}})
        return ollama_response(request)

    with client(workdir / "stand.sqlite", handler) as c:
        c.put("settings", json=ENABLED.model_dump())
        assert c.post("queries", json=SPEC.model_dump()).status_code == 409
        assert len(calls) == 2


async def automatic(timer):
    timer.tick()
    if timer.preparation:
        await timer.preparation


def test_scheduler_uses_remaining_phrases_once_and_obeys_budget(workdir):
    calls = []

    def handler(request):
        if request.url.path == "/api/chat":
            calls.append(1)
        return ollama_response(request)

    with instance(workdir / "stand.sqlite") as c:
        state = c.app.state
        c.portal.call(state.local.provider.close)
        state.local.provider = OllamaProvider(http.MockTransport(handler))
        state.local.store.configure(ENABLED)
        timer = state.scheduler
        now = datetime(2026, 3, 1, 15, tzinfo=UTC)
        state.quota.now = timer.now = lambda: now
        plan = dict(
            timer.read()["plan"], enabled=True, topics=[SPEC.topic], count=2, limit=5, use_ai=True
        )
        assert c.put("schedule", json=plan).is_success
        for expected in (2, 4, 5, 5):
            now += timedelta(hours=1)
            c.portal.call(automatic, timer)
            result = finished(c)
            assert result["quota"]["used"]["auto"] == expected
        assert len(calls) == 1
        assert len({q for job in result["history"] for q in job["spec"]["queries"]}) == 5
        assert result["schedule"]["reason"] == "quota"


@pytest.mark.parametrize("cancel", [False, True])
def test_auto_explicit_fallback_but_never_on_cancel(workdir, cancel):
    with instance(workdir / "stand.sqlite") as c:
        state = c.app.state
        state.local.store.configure(ENABLED)
        timer = state.scheduler
        now = datetime(2026, 3, 1, 15, tzinfo=UTC)
        state.quota.now = timer.now = lambda: now
        calls = []

        async def fail(*args):
            calls.append(1)
            raise InferenceCancelled("Стоп") if cancel else LocalError("Модель недоступна.")

        state.local.run = fail
        plan = dict(
            timer.read()["plan"],
            enabled=True,
            topics=[SPEC.topic],
            count=1,
            interval=1,
            use_ai=True,
        )
        c.put("schedule", json=plan)
        for _ in range(2):
            now += timedelta(minutes=2)
            c.portal.call(automatic, timer)
            data = finished(c)
        assert data["quota"]["used"]["auto"] == (0 if cancel else 2)
        assert ("пропущен" if cancel else "библиотека") in data["schedule"]["notice"]
        assert len(calls) == (2 if cancel else 1)


def test_auto_plan_changed_during_model_call(workdir):
    with instance(workdir / "stand.sqlite") as c:
        state = c.app.state
        state.local.store.configure(ENABLED)
        timer = state.scheduler
        now = datetime(2026, 3, 1, 15, tzinfo=UTC)
        state.quota.now = timer.now = lambda: now

        async def delay(*args):
            await asyncio.sleep(30)

        state.local.run = delay
        plan = dict(timer.read()["plan"], enabled=True, topics=[SPEC.topic], use_ai=True)
        c.put("schedule", json=plan)
        now += timedelta(hours=2)
        c.portal.call(timer.tick)
        assert not timer.preparation.done()
        c.put("schedule", json=dict(plan, paused=True))
        assert timer.preparation.done()
        assert not finished(c)["history"]

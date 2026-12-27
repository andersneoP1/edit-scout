from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx2 as http

from backend.live.scheduler import Schedule, allowed, next_window
from tests.stand import respond

from .test_jobs import finished, instance


def test_retries_cannot_overrun_cycle():
    def handler(request):
        if request.url.path.endswith("/search"):
            return http.Response(503, json={})
        return respond(request)

    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    with instance(path, handler) as c:
        state = c.app.state
        state.youtube.backoff = 0
        timer = state.scheduler
        now = datetime(2026, 3, 1, 15, 0, tzinfo=UTC)
        state.quota.now = timer.now = lambda: now
        plan = dict(timer.read()["plan"], enabled=True, count=2)
        assert c.put("schedule", json=plan).is_success
        now += timedelta(hours=1)
        c.portal.call(timer.tick)
        entry = finished(c)["history"][0]
        assert entry["error"] == "cycle" and entry["spent"] == {"search": 2, "other": 0}


def test_overnight():
    monday = datetime(2026, 1, 5, 22, 30)
    plan = Schedule(days=[0], topics=["IT"], start="22:00", end="04:00")
    assert allowed(plan, monday) and allowed(plan, monday + timedelta(hours=4))
    assert not allowed(plan, monday + timedelta(hours=6))
    assert next_window(plan, monday.replace(hour=12).astimezone()).astimezone().hour == 22


def test_schedule_restart_pause_rotate_and_daily_budget():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    with instance(path) as c:
        state = c.app.state
        timer = state.scheduler
        now = datetime(2026, 3, 1, 15, 0, tzinfo=UTC)
        state.quota.now = timer.now = lambda: now
        initial = finished(c)["schedule"]["plan"]
        assert not initial["enabled"] and len(initial["topics"]) == 15
        assert initial["count"] == 3 and initial["interval"] == 60 and initial["limit"] == 45
        plan = dict(initial, enabled=True, topics=["IT", "Бизнес"], limit=4)
        assert c.put("schedule", json=dict(plan, days=[])).status_code == 422
        assert c.put("schedule", json=plan).is_success
        c.portal.call(timer.tick)
        assert not finished(c)["history"]
        now += timedelta(hours=2)
        c.portal.call(timer.tick)
        data = finished(c)
        assert len(data["history"]) == 1 and data["quota"]["used"]["auto"] == 3
        first = data["history"][0]["spec"]["queries"]
        assert c.put("schedule", json=dict(plan, paused=True)).json()["next_run"] is None
        now += timedelta(hours=2)
        c.portal.call(timer.tick)
        assert len(finished(c)["history"]) == 1
        c.put("schedule", json=plan)
        now += timedelta(hours=1)
        c.portal.call(timer.tick)
        data = finished(c)
        assert data["quota"]["used"]["auto"] == 4
        assert not set(first).intersection(data["history"][0]["spec"]["queries"])
        now += timedelta(hours=2)
        c.portal.call(timer.tick)
        assert len(finished(c)["history"]) == 2 and timer.read()["reason"] == "quota"
        with state.live.transaction() as db:
            db.put(
                "settings", "schedule", dict(data["schedule"], next_run="2000-01-01T00:00:00+00:00")
            )
    with instance(path) as c:
        d = finished(c)
        assert len(d["history"]) == 2 and d["schedule"]["plan"]["enabled"]
        assert datetime.fromisoformat(d["schedule"]["next_run"]) > datetime.now(UTC)
        c.delete("connection")
        assert not finished(c)["schedule"]["plan"]["enabled"]

import asyncio
from pathlib import Path
from time import sleep
from uuid import uuid4

import httpx2 as http
from fastapi.testclient import TestClient

from backend.api import create_app
from tests.stand import MemoryVault, respond


def instance(path, handler=respond, configured=True):
    env = {"YOUTUBE_API_KEY": "stand-pass"} if configured else {}
    return TestClient(
        create_app(
            path, environment=env, transport=http.MockTransport(handler), vault=MemoryVault()
        ),
        base_url="http://testserver/api/live/",
        headers={"X-EditScout": "live"},
    )


def finished(client):
    for _ in range(100):
        data = client.get("workspace").json()
        if not data["active"]:
            return data
        sleep(0.01)
    raise AssertionError("Активное задание")


MANUAL = {"mode": "manual", "queries": ["кофейня"]}


def test_search_page_history_and_replay():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    with instance(path, configured=False) as c:
        assert c.post("search", json=MANUAL).json() == {"detail": "missing"}
    with instance(path) as c:
        assert c.post("search", json=dict(MANUAL, mode="auto")).status_code == 409
        assert c.post("search", json=dict(MANUAL, queries=["a", "b"])).status_code == 422
        job = c.post("search", json=MANUAL).json()["id"]
        data = finished(c)
        entry = data["history"][0]
        assert entry["status"] == "done" and entry["spent"] == {"search": 1, "other": 2}
        assert "standclip" not in str(entry)
        group = c.get(f"results/{job}").json()[0]
        assert group["next"] and "token" not in group and len(group["items"]) == 3
        assert c.post(f"page/{job}/3").status_code == 409
        page = c.post(f"page/{job}/0").json()["id"]
        assert finished(c)["quota"]["used"]["manual"] == 2
        assert not c.get(f"results/{page}").json()[0]["next"]
        topic = dict(MANUAL, mode="topic", topics=["Бизнес"], queries=["запуск", "аренда"])
        c.post("search", json=topic)
        latest = finished(c)["history"][0]
        # Одинаковые результаты двух фраз требуют только одной пары пакетных запросов.
        assert latest["completed"] == 2 and latest["spent"] == {"search": 2, "other": 2}
        first, second = c.get("results/" + latest["id"]).json()
        assert first["items"] == second["items"] and first["query"] != second["query"]
        assert first["items"][0]["madeForKids"] is False
        assert c.post("search", json=latest["spec"]).is_success
        again = finished(c)
        assert again["quota"]["used"]["topic"] == 4
        assert again["history"][0]["spent"]["other"] == 2
        c.delete(f"history/{job}")
        assert c.get(f"results/{job}").status_code == 409
        with c.app.state.live.transaction() as db:
            db.put("history", "crash", dict(entry, status="running"))
    with instance(path) as c:
        data = finished(c)
        assert data["history"][0]["status"] == "interrupted" and data["quota"]["total"] == 6


def test_stop_and_resume():
    async def slow(request):
        await asyncio.sleep(1)
        return respond(request)

    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    with instance(path, slow) as c:
        c.post("search", json=MANUAL)
        assert c.post("search", json=MANUAL).json()["detail"] == "busy"
        assert c.post("stop").is_success
        assert finished(c)["history"][0]["status"] == "cancelled"
        assert c.post("search", json=MANUAL).is_success
        c.delete("connection")
        assert not finished(c)["connection"]["available"]

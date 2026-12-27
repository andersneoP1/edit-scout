import json
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app

headers = {"x-editscout": "demo"}


@pytest.fixture
def database_path():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


@pytest.fixture
def client(database_path):
    with TestClient(create_app(database_path, delay=0), headers=headers) as c:
        yield c


def data(client):
    response = client.get("/api/workspace")
    assert response.status_code == 200
    return response.json()


def test_api_and_stream(client):
    assert client.get("/api/health").json()["mode"] == "demo"
    assert len(data(client)["people"]) == 150
    assert len(data(client)["results"]) == 30
    result = client.post("/api/search", json={"filters": {"limit": 15}})
    events = [json.loads(line) for line in result.iter_lines()]
    assert [e["stage"] for e in events[:-1]] == list(range(7))
    assert events[-2]["processed"] == 150
    assert events[-2]["found"] == len(events[-1]["ids"]) == 15
    assert events[-1]["history"] == data(client)["history"][0]
    failed = client.post("/api/search", json={"filters": {}, "simulate_error": True})
    assert "error" in json.loads(failed.text.splitlines()[-1])
    assert len(data(client)["history"]) == 1
    assert client.delete("/api/history/1").is_success
    assert not data(client)["history"]
    client.app.state.searching = True
    assert client.post("/api/search", json={"filters": {}}).status_code == 409


def test_state_and_csv(client):
    ids = data(client)["results"][:2]
    change = {
        "ids": ids + ids,
        "saved": True,
        "favorite": True,
        "status": "Подходит",
        "note": "=formula",
    }
    for _ in range(2):
        result = client.patch("/api/candidates", json=change)
        assert len(result.json()) == 2 and result.json()[ids[0]]["viewed"]
    assert sum(row["state"]["saved"] for row in data(client)["people"]) == 2
    assert (
        client.patch("/api/candidates", json={"ids": [*ids, "absent"], "saved": False}).status_code
        == 404
    )
    csv = client.post("/api/export", json={"ids": ids + ids}).content.decode("utf-8-sig")
    assert len(csv.splitlines()) == 3 and "'=formula" in csv
    client.patch("/api/candidates", json={"ids": ids, "saved": False, "excluded": True})
    assert not set(data(client)["results"]) & set(ids)
    assert client.post("/api/export", json={"ids": ids}).status_code == 422


def test_preset_validation_and_reset(client):
    preset = {"name": "Бизнес", "filters": {"topic": "Бизнес"}}
    assert client.post("/api/presets", json=preset).json()["name"] == "Бизнес"
    assert client.post("/api/presets", json=preset).status_code == 409
    assert data(client)["presets"][0]["filters"]["topic"] == "Бизнес"
    assert client.delete("/api/presets/1").is_success
    assert client.put("/api/settings", json={"weights": {"format": 50}}).status_code == 422
    assert (
        client.post(
            "/api/search", json={"filters": {"min_views": 100, "max_views": 20}}
        ).status_code
        == 422
    )
    assert client.post("/api/reset", json={"confirm": False}).status_code == 422
    assert (
        client.post("/api/reset", headers={"x-editscout": "no"}, json={"confirm": True}).status_code
        == 403
    )
    client.post("/api/presets", json=preset)
    assert client.post("/api/reset", json={"confirm": True}).is_success
    assert not data(client)["presets"] and len(data(client)["people"]) == 150


def test_restart(database_path):
    path = database_path
    with TestClient(create_app(path), headers=headers) as client:
        client.put("/api/settings", json={"view": "table", "filters": {"limit": 9}})
        client.patch("/api/candidates", json={"ids": ["demo-001"], "saved": True, "note": "Тест"})
    with TestClient(create_app(path), headers=headers) as client:
        saved = data(client)
        assert saved["settings"]["view"] == "table" and len(saved["results"]) == 9
        assert (
            saved["people"][0]["state"]["note"] == "Тест" and saved["people"][0]["state"]["saved"]
        )

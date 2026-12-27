from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.api import create_app


def test_separate_workspaces():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    with TestClient(create_app(path), headers={"X-EditScout": "demo"}) as client:
        store = client.app.state.live
        assert store.path != path
        data = client.get("/api/live/workspace").json()
        assert not any(data[k] for k in ("history", "collections", "presets", "reviews"))
        assert "demo-" not in str(data)
        with store.transaction() as r:
            r.put("reviews", "check", {"note": "Личная запись"})
            r.put("cache", "expired", {"name": "expired"}, 1)
        assert client.post("/api/reset", json={"confirm": True}).is_success
        assert "Личная запись" not in client.get("/api/workspace").text
        assert store.get("cache", "expired") is None
    with TestClient(create_app(path)) as client:
        assert client.app.state.live.get("reviews", "check")["note"] == "Личная запись"
    path.unlink()
    store.path.unlink()


def test_player_origin_serves_only_the_bridge(workdir):
    with TestClient(create_app(workdir / "app.db"), base_url="http://player.localhost") as client:
        assert client.get("/api/live/workspace").status_code == 403
        assert client.get("/").status_code == 403
        response = client.get("/yt-player.html", headers={"Sec-Fetch-Site": "cross-site"})
        assert "default-src 'none'" in response.headers["Content-Security-Policy"]
        assert client.post("/yt-player.js").status_code == 403

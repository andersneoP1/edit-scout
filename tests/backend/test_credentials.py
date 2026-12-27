import sys
from pathlib import Path
from uuid import uuid4

import httpx2 as http
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.live.credentials import WindowsVault


class MemoryVault:
    value = None

    def read(self):
        return self.value

    def save(self, key):
        self.value = key

    def remove(self):
        self.value = None


@pytest.mark.skipif(sys.platform != "win32", reason="Credential Manager requires Windows")
def test_system_vault():
    vault = WindowsVault("EditScout/QA/" + uuid4().hex)
    marker = uuid4().hex
    try:
        vault.save(marker)
        assert vault.read() == marker
    finally:
        vault.remove()
    assert vault.read() is None


def test_local_origin_and_no_echo(caplog):
    vault = MemoryVault()
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    example = uuid4().hex

    def handler(r):
        if r.headers["x-goog-api-key"] != example:
            return http.Response(400, json={"error": {"errors": [{"reason": "keyInvalid"}]}})
        return http.Response(200, json={"items": [{"id": "ru"}]})

    with TestClient(
        create_app(path, vault=vault, transport=http.MockTransport(handler), environment={}),
        headers={"X-EditScout": "live"},
    ) as c:
        url = "/api/live/connection"
        assert c.get(url).json()["connection"]["status"] == "missing"
        assert c.post(url + "/test", json={}).json()["result"] == "missing"
        assert (
            c.post(
                url + "/save", headers={"origin": "https://example.com"}, json={"key": example}
            ).status_code
            == 403
        )
        assert (
            c.post(
                url + "/save", headers={"origin": "http://testserver:5555"}, json={"key": example}
            ).status_code
            == 403
        )
        assert (
            c.post(
                url + "/save", headers={"X-EditScout": "demo"}, json={"key": example}
            ).status_code
            == 403
        )
        assert example not in c.post(url + "/test", json={"extra": example}).text
        assert c.post(url + "/test", json={"key": example}).json()["result"] == "connected"
        assert vault.value is None
        saved = c.post(
            url + "/save", headers={"origin": "http://testserver"}, json={"key": example}
        )
        assert vault.value == example and example not in saved.text
        assert c.post(url + "/save", json={"key": uuid4().hex}).json()["result"] == "invalid"
        assert vault.value == example
        for route in (url, "/api/workspace", "/api/live/workspace"):
            assert example not in c.get(route).text
        assert c.delete(url).json()["connection"]["available"] is False
        assert vault.value is None
    assert example not in caplog.text
    for f in (path, c.app.state.live.path):
        assert example.encode() not in f.read_bytes()
        f.unlink()


def test_env_can_be_disabled_across_restarts():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    env = {"YOUTUBE_API_KEY": uuid4().hex}
    for i in range(2):
        with TestClient(
            create_app(path, environment=env, vault=MemoryVault()), headers={"X-EditScout": "live"}
        ) as c:
            url = "/api/live/connection"
            assert c.get(url).json()["connection"]["available"] == (i == 0)
            assert c.delete(url).is_success
    path.unlink()
    c.app.state.live.path.unlink()

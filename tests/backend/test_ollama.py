import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx2 as http
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.local.diagnostics import Advice, diagnose
from backend.local.ollama import LocalError, MemoryPressure, OllamaProvider, validate_output
from backend.local.settings import AISettings
from tests.ollama_stand import ollama_response
from tests.stand import MemoryVault

HEADERS = {"X-EditScout": "local"}
ENABLED = AISettings(enabled=True)


def client(path, handler=ollama_response):
    def deny(request):
        raise AssertionError("Unexpected request to YouTube")

    return TestClient(
        create_app(
            path,
            transport=http.MockTransport(deny),
            ollama_transport=http.MockTransport(handler),
            environment={},
            vault=MemoryVault(),
        ),
        base_url="http://testserver/api/local/",
        headers=HEADERS,
    )


def test_local_settings_and_real_boundaries(workdir):
    db = workdir / "stand.sqlite"
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return ollama_response(request)

    with client(db, handler) as c:
        assert not c.get("settings").json()["enabled"]
        assert c.post("test/text").status_code == 409 and not calls
        assert c.post("check").status_code == 409 and not calls
        assert c.put("settings", headers={"X-EditScout": "live"}, json={}).status_code == 403
        for bad in (
            {"timeout": 1},
            {"context": 262144},
            {"address": "https://example.com"},
            {"model": "./x"},
        ):
            assert c.put("settings", json=bad).status_code == 422
        assert c.put("settings", json=ENABLED.model_dump()).is_success
        status = c.post("check").json()
        assert status["version"] == "test-local" and len(status["models"]) == 1
        assert status["selected"]["active_context"] == 4096
        assert c.post("test/text").json()["output"]["advice"].startswith("Стенд")
        assert c.post("test/image").json()["output"]["right"] == "оранжевый квадрат"
        assert c.get("control.png").content.startswith(b"\x89PNG")
        assert c.app.state.local.store.path != c.app.state.live.path
        assert c.get("http://testserver/api/live/workspace").json()["quota"]["total"] == 0
        c.put("settings", json={"enabled": True, "model": "alias"})
        assert c.post("test/text").status_code == 409
        assert calls.count("/api/chat") == 2
    with client(db) as c:
        assert c.get("settings").json()["model"] == "alias"
        assert c.put("settings", json={"enabled": False}).is_success
        assert c.post("test/image").status_code == 409


@pytest.mark.parametrize(
    "data",
    [
        "not-json",
        "[]",
        '{"advice":"мало"}',
        '{"advice":123456789}',
        '{"advice":"обычный ответ","exec":"cmd"}',
        '{"advice":"первый ответ","advice":"второй ответ"}',
        '{"advice":"обычный ответ"} extra',
        '{"advice":"        "}',
        "x" * 65537,
    ],
)
def test_invalid_structured_output(data):
    with pytest.raises(LocalError):
        validate_output(data, Advice)


@pytest.mark.parametrize(
    ("status", "code", "attempts"),
    [
        (502, "отклонила", 2),
        (404, "недоступны", 1),
        (307, "отклонила", 1),
        # Одна дополнительная попытка сервиса с уменьшенным контекстом после OOM.
        (500, "памяти", 2),
        (200, "формату", 1),
    ],
)
def test_errors_and_no_redirects(workdir, status, code, attempts):
    calls = []

    def handler(r):
        if r.url.path != "/api/chat":
            return ollama_response(r)
        calls.append(1)
        if status == 200:
            return http.Response(200, json={"done": True, "message": {"content": "raw-private"}})
        return http.Response(
            status,
            json={"error": "CUDA out of memory raw-private" if status == 500 else "raw-private"},
            headers={"Location": "https://example.com"},
        )

    with client(workdir / "demo.db", handler) as c:
        c.put("settings", json=ENABLED.model_dump())
        response = c.post("test/text")
        assert response.status_code == 409 and "raw-private" not in response.text
        assert code in response.json()["detail"] and len(calls) == attempts


def test_connection_failure_timeout_and_oom():
    async def run():
        for exc in (http.ConnectError("private"), http.ReadTimeout("private"), TimeoutError()):

            def offline(request, exc=exc):
                raise exc

            provider = OllamaProvider(http.MockTransport(offline))
            try:
                with pytest.raises(LocalError) as error:
                    await provider.inspect(ENABLED.model)
                assert "private" not in str(error.value)
            finally:
                await provider.close()

        def oom(request):
            if request.url.path == "/api/chat":
                return http.Response(500, json={"error": "out of memory"})
            return ollama_response(request)

        provider = OllamaProvider(http.MockTransport(oom))
        try:
            with pytest.raises(MemoryPressure):
                await diagnose(provider, ENABLED, "image")
        finally:
            await provider.close()

    asyncio.run(run())


def test_cancel_and_retry_without_blocking_ui(workdir):
    entered = threading.Event()

    async def handler(request):
        if request.url.path == "/api/chat" and not entered.is_set():
            entered.set()
            await asyncio.sleep(15)
        return ollama_response(request)

    with client(workdir / "stand.sqlite", handler) as c, ThreadPoolExecutor(1) as pool:
        c.put("settings", json=ENABLED.model_dump())
        slow = pool.submit(c.post, "test/image")
        assert entered.wait(3)
        assert c.get("http://testserver/api/health").is_success
        assert c.post("test/text").status_code == 409
        assert c.post("stop").is_success
        assert "отменён" in slow.result(timeout=2).json()["detail"]
        assert c.post("test/text").is_success


def test_no_vision_or_local_format(workdir):
    def handler(request):
        if request.url.path == "/api/show":
            info = ollama_response(request).json()
            info["capabilities"] = ["completion"]
            return http.Response(200, json=info)
        return ollama_response(request)

    with client(workdir / "stand.sqlite", handler) as c:
        c.put("settings", json=ENABLED.model_dump())
        assert "изображения" in c.post("test/image").json()["detail"]
        assert c.post("test/text").is_success

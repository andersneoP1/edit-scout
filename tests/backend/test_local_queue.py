import asyncio
import base64
import json
import struct
import threading
from dataclasses import asdict
from time import sleep

import httpx2 as http
import pytest

from backend.local import resources
from backend.local.ollama import LocalError
from backend.local.queue import HISTORY, MAX_JOBS, Job, LocalQueue
from backend.local.resources import PROFILES, ResourceMonitor, bounded, nvidia
from backend.local.settings import AISettings, LocalStore
from tests.ollama_stand import ollama_response

from .test_ollama import ENABLED, client


def finished(c, key):
    for _ in range(100):
        data = c.get("jobs/" + key).json()
        if data["job"]["status"] in ("completed", "failed", "cancelled", "interrupted"):
            return data
        sleep(0.025)
    raise AssertionError("Очередь не завершила тест")


def test_api_queue_and_cancel_each(workdir):
    enter = threading.Event()

    async def handler(request):
        if request.url.path == "/api/chat" and not enter.is_set():
            enter.set()
            await asyncio.sleep(15)
        return ollama_response(request)

    db = workdir / "stand.sqlite"
    with client(db, handler) as c:
        assert c.post("jobs/text").status_code == 409
        assert c.put("settings", json={"profile": "unknown"}).status_code == 422
        c.put("settings", json=ENABLED.model_dump())
        assert c.post("jobs/queries").status_code == 409
        a = c.post("jobs/text").json()["id"]
        assert enter.wait(3)
        assert c.post("jobs/text").status_code == 409
        b = c.post(
            "jobs/queries", json={"topic": "Бизнес", "description": "конфиденциально"}
        ).json()["id"]
        d = c.post("jobs/image").json()["id"]
        entries = c.get("resources").json()
        assert set(entries["profiles"]) == set(PROFILES) and entries["system"]["gpu"] is None
        assert "конфиденциально" not in str(entries)
        assert [j["status"] for j in entries["jobs"]].count("pending") == 2
        assert c.post(f"jobs/{b}/cancel").json()["cancelled"]
        assert not c.post(f"jobs/{b}/cancel").json()["cancelled"]
        assert finished(c, b)["job"]["status"] == "cancelled"
        assert c.post(f"jobs/{a}/cancel").json()["cancelled"]
        assert finished(c, a)["job"]["status"] == "cancelled"
        data = finished(c, d)
        assert (
            data["job"]["status"] == "completed"
            and data["result"]["output"]["left"] == "синий круг"
        )
        again = c.post("jobs/text").json()["id"]
        assert finished(c, again)["job"]["status"] == "completed"
    with client(db) as c:
        assert finished(c, d)["result"] is None
        assert len(c.get("jobs").json()) == 4
        assert c.get("jobs/unknown").status_code == 409


def test_reduced_oom_retry(workdir):
    calls = []

    def handler(request):
        if request.url.path == "/api/chat":
            body = json.loads(request.content)
            image = base64.b64decode(body["messages"][-1]["images"][0])
            calls.append((body["options"]["num_ctx"], struct.unpack(">II", image[16:24])))
            if len(calls) == 1:
                return http.Response(500, json={"error": "CUDA out of memory"})
        return ollama_response(request)

    with client(workdir / "test.db", handler) as c:
        c.put("settings", json=ENABLED.model_dump())
        job = finished(c, c.post("jobs/image").json()["id"])["job"]
        assert job["status"] == "completed" and "2048" in job["notices"][0]
        assert calls == [(4096, (384, 224)), (2048, (192, 112))]
        assert c.get("settings").json()["profile"] == "balanced"


def test_measure_low_vram_and_offline_service(workdir, monkeypatch):
    calls = []

    def handler(request):
        if request.url.path == "/api/chat":
            calls.append(json.loads(request.content)["options"]["num_ctx"])
            return http.Response(404, json={"error": "offline private"})
        return ollama_response(request)

    monkeypatch.setattr(resources, "measure", lambda with_gpu: {"gpu": {"free_mib": 250}})
    with client(workdir / "test.db", handler) as c:
        c.put("settings", json=ENABLED.model_dump())
        job = finished(c, c.post("jobs/queries", json={"topic": "тест"}).json()["id"])["job"]
        assert job["status"] == "failed" and "private" not in str(job)
        assert calls == [2048] and job["notices"]


def test_queue_state_interruption_dedup_and_cleanup(workdir):
    async def go():
        store = LocalStore(workdir / "test.db")
        stale = Job("queries", "eco", status="running")
        with store.transaction() as db:
            db.put("jobs", stale.id, asdict(stale))
        q = LocalQueue(store)
        assert q.records()[0]["status"] == "interrupted"
        entered = asyncio.Event()

        async def waiting(progress):
            progress.step("Анализ сцен", 1, 3)
            entered.set()
            await asyncio.sleep(15)

        cleaned = []
        tasks = [
            q.submit(
                "video",
                "balanced",
                str(i),
                waiting,
                requires_ai=i % 2 == 0,
                cleanup=lambda i=i: cleaned.append(i),
            )
            for i in range(MAX_JOBS)
        ]
        with pytest.raises(LocalError, match="заполнена"):
            q.submit("image", "eco", "test", waiting)
        with pytest.raises(LocalError, match="уже"):
            q.submit("video", "eco", "1", waiting)
        await entered.wait()
        assert tasks[0].job.completed == 1 and tasks[0].job.total == 3
        await q.stop(ai_only=True)
        assert all(t.job.status == "cancelled" for t in tasks[::2])
        assert all(t.job.status in ("preparing", "running", "pending") for t in tasks[1::2])
        await q.close()
        assert not q.tickets() and all(t.job.status == "interrupted" for t in tasks[1::2])
        assert sorted(cleaned) == list(range(MAX_JOBS))
        store.close()

    asyncio.run(go())


def test_queue_serial_progress_and_history_limit(workdir):
    async def go():
        store = LocalStore(workdir / "test.db")
        q = LocalQueue(store)
        events = []

        async def op(progress):
            events.append("start")
            await asyncio.sleep(0)
            events.append("end")
            return "output"

        async def bad(progress):
            raise ValueError("sensitive")

        first = q.submit("text", "maximum", "a", op)
        second = q.submit("text", "eco", "b", op)
        failing = q.submit("text", "eco", "c", bad)
        await asyncio.gather(q.wait(first), q.wait(second))
        with pytest.raises(LocalError):
            await q.wait(failing)
        assert events == ["start", "end", "start", "end"] and "sensitive" not in str(q.records())
        for _ in range(HISTORY):
            await q.wait(q.submit("text", "balanced", "repeat", op))
        assert len(q.records()) == HISTORY and q.result(first.job.id) is None
        await q.close()
        store.close()

    asyncio.run(go())


def test_monitor_reuses_measurement_handles_absent_and_partial_data(monkeypatch):
    calls = []

    def sample(with_gpu):
        calls.append(1)
        return {"cpu": None}

    monkeypatch.setattr(resources, "measure", sample)

    async def go():
        m = ResourceMonitor()
        await asyncio.gather(*(m.read() for _ in range(5)))
        assert len(calls) == 1
        m.expires = 0
        assert await m.read() == {"cpu": None} and len(calls) == 2

    asyncio.run(go())
    monkeypatch.setattr(resources.shutil, "which", lambda _: None)
    assert nvidia() is None
    monkeypatch.setattr(resources.shutil, "which", lambda _: "nvidia-smi")
    monkeypatch.setattr(
        resources.subprocess,
        "check_output",
        lambda *args, **kwargs: b"Test GPU, 8192, 7342, 740, N/A, 53",
    )
    assert nvidia()["percent"] is None and nvidia()["temperature"] == 53
    assert bounded(AISettings(profile="eco", context=6144)).context == 2048

import asyncio
import time

import pytest

from backend.local.ollama import LocalError
from backend.media import library, service, uploads
from backend.media.audio import Audio
from backend.media.scenes import Scanner
from backend.media.vision import Vision

from .test_media_io import FILE_HEADERS, MOVIE, fake_probe
from .test_ollama import client
from .test_vision import frame


async def scan(path, info, clip, *args):
    scanner = Scanner(clip, 4, 4)
    for i in range(round(clip.length * 4)):
        scanner.add(bytes([i % 255]), 70 if i % 16 == 0 and i else 0, i % 16 != 0, None)
    return scanner.result().model_copy(update={"method": "FFmpeg + OpenCV"})


async def sound(path, info, clip, pcm, progress):
    return Audio(
        duration=clip.length,
        lufs=-20,
        peak_db=-6,
        rms_db=-23,
        silent=False,
        quiet=[],
        clipping=[],
        jumps=[],
        envelope=[],
        limited=False,
    )


async def slides(path, info, times, settings, provider, monitor, progress):
    return Vision(model=settings.model, planned=3, failed=0, frames=[frame(1), frame(5), frame(9)])


@pytest.fixture
def media(monkeypatch):
    monkeypatch.setattr(uploads, "inspect_file", fake_probe)
    monkeypatch.setattr(service, "scan", scan)
    monkeypatch.setattr(service, "measure", sound)
    monkeypatch.setattr(service, "speech_id", lambda name: None)
    monkeypatch.setattr(service, "inspect_frames", slides)


def upload(c, body=MOVIE):
    response = c.post("media/uploads", content=body, headers=FILE_HEADERS)
    assert response.is_success
    return response.json()


def submit(c, entry, repeat=False, **options):
    return c.post(
        "media/uploads/" + entry["token"] + "/jobs",
        json={"options": {"depth": "technical", **options}, "repeat": repeat},
    )


def wait(c, key):
    for _ in range(300):
        job = c.get("jobs/" + key).json()["job"]
        if job["status"] not in ("running", "pending", "preparing"):
            return job
        time.sleep(0.01)
    raise AssertionError("Нет ответа очереди")


def analyze(c, entry, **options):
    key = submit(c, entry, **options).json()["job"]["id"]
    job = wait(c, key)
    assert job["status"] == "completed" and job["report_id"] == key
    return c.get("media/reports/" + key).json()


def test_reports_keep_edits_reopen_and_check_optimistic_revision(media, workdir):
    path = workdir / "test.db"
    with client(path) as c:
        entry = upload(c)
        assert not entry["previous"]
        assert submit(c, entry, depth="full").status_code == 409
        assert submit(c, entry, end=50).status_code == 409
        assert submit(c, entry, start=-1).status_code == 422
        first = analyze(c, entry)
        header = first["summary"]
        assert header["status"] == "completed" and first["audio"]["lufs"] == -20
        assert len(first["assessment"]["rating"]["criteria"]) == 14
        assert not first["transcript"] and not first["vision"] and not c.app.state.uploads.items
        route = "media/reports/" + header["id"]
        assert c.patch(route, json={"revision": 1, "url": "bad"}).status_code == 422
        assert c.patch(route, json={"revision": 1, "weights": {"sound": -2}}).status_code == 422
        assert c.patch(route, json={"revision": 1, "note": "Проверить первую склейку"}).is_success
        assert c.patch(route, json={"revision": 1, "note": "Заменить"}).status_code == 409
        saved = c.patch(route, json={"revision": 2, "weights": {"sound": 78}}).json()
        assert saved["summary"]["note"] == "Проверить первую склейку"
        assert saved["assessment"]["rating"]["weights"]["sound"] == 78
        assert c.get("media/reports").json() == [saved["summary"]]
    with client(path) as c:
        assert c.get(route).json() == saved
        assert c.delete(route + "?revision=2").status_code == 409
        assert c.delete(route + "?revision=3").is_success
        assert c.get(route).status_code == 409 and not c.get("media/reports").json()
        assert c.get("jobs/" + header["id"]).json()["job"]["report_id"] is None


def test_duplicate_identity_and_explicit_repeat(media, workdir, monkeypatch):
    with client(workdir / "x.db") as c:
        first = analyze(c, upload(c))["summary"]
        again = upload(c)
        assert again["previous"] == [first]
        assert submit(c, again, end=first["clip"]["end"]).json()["duplicate"] == first
        assert not c.app.state.uploads.items[again["token"]].reserved
        assert analyze(c, again, repeat=True)["summary"]["id"] != first["id"]
        assert analyze(c, upload(c), start=3)["summary"]["clip"]["start"] == 3
        changed = upload(c, MOVIE + b"changed")
        assert not changed["previous"]
        assert analyze(c, changed)["summary"]["digest"] != first["digest"]
        monkeypatch.setattr(library, "ALGORITHM", "next")
        monkeypatch.setattr(service, "ALGORITHM", "next")
        assert analyze(c, upload(c))["summary"]["algorithm"] == "next"
        assert len(c.get("media/reports").json()) == 5


def test_partial_report_model_change_and_unavailable_modalities(media, workdir, monkeypatch):
    with client(workdir / "x.db") as c:
        c.put("settings", json={"enabled": True})
        first = analyze(c, upload(c), depth="full")
        assert first["summary"]["status"] == "partial"
        assert first["vision"]["frames"] and first["audio"] and first["transcript"] is None
        assert first["summary"]["models"]["vision_digest"] == "1" * 64
        assert first["notices"] and first["summary"]["overall"] is not None
        old = c.app.state.local.provider.inspect

        async def variant(name):
            state = await old(name)
            state["selected"].digest = "2" * 64
            return state

        monkeypatch.setattr(c.app.state.local.provider, "inspect", variant)
        second = analyze(c, upload(c), depth="full")
        assert second["summary"]["models"]["vision_digest"] == "2" * 64

        async def unavailable(*args):
            raise LocalError("Недоступно")

        monkeypatch.setattr(c.app.state.local.provider, "inspect", unavailable)
        monkeypatch.setattr(service, "measure", unavailable)
        third = analyze(c, upload(c), depth="full")
        assert third["summary"]["status"] == "partial" and third["scenes"] and not third["vision"]
        assert not third["audio"] and not c.app.state.uploads.items


def test_cancel_waiting_and_active_cleans_only_own_files(media, workdir, monkeypatch):
    async def slow(*args):
        await asyncio.sleep(60)

    monkeypatch.setattr(service, "scan", slow)
    with client(workdir / "x.db") as c:
        folder = c.app.state.uploads.directory
        item = upload(c)
        active = submit(c, item).json()["job"]["id"]
        assert c.delete("media/uploads/" + item["token"]).status_code == 409
        duplicate = upload(c)
        assert submit(c, duplicate).status_code == 409
        pending = submit(c, upload(c, MOVIE + b"different")).json()["job"]["id"]
        for key in (pending, active):
            assert c.post("jobs/" + key + "/cancel").json()["cancelled"]
            assert wait(c, key)["status"] == "cancelled"
        assert len(list(folder.iterdir())) == 1 and not c.get("media/reports").json()
        monkeypatch.setattr(service, "scan", scan)
        assert analyze(c, duplicate)["summary"]["status"] == "completed"
        assert not list(folder.iterdir())


def test_compare_distinct_content_and_preserve_group_note_after_deletion(
    media, workdir, monkeypatch
):
    path = workdir / "selection.sqlite3"

    async def varied_sound(*args):
        data = await sound(*args)
        if args[0].stat().st_size != len(MOVIE):
            data.lufs = -32
        return data

    monkeypatch.setattr(service, "measure", varied_sound)
    with client(path) as c:
        c.put("settings", json={"enabled": True})
        first = analyze(c, upload(c), depth="full")["summary"]["id"]
        other = analyze(c, upload(c, MOVIE + b"2"), depth="full")["summary"]["id"]
        again = analyze(c, upload(c), repeat=True, depth="full")["summary"]["id"]
        assert c.post("media/compare", json={"report_ids": [first]}).status_code == 422
        assert c.post("media/compare", json={"report_ids": [first, first]}).status_code == 422
        duplicate = c.post("media/compare", json={"report_ids": [first, again]}).json()
        assert duplicate["unique_files"] == 1 and duplicate["loudness_range"] is None
        assert not duplicate["strengths"] and not duplicate["issues"]
        spec = {"report_ids": [first, other, again]}
        result = c.post("media/compare", json=spec).json()
        assert result["unique_files"] == 2 and result["loudness_range"] == 12
        assert "2 из 2" in result["style"] and result["strengths"]
        assert result["rows"][2]["counted"] is False
        assert result["rows"][0]["scores"]["captions"] is None
        group = c.post(
            "media/collections", json={**spec, "name": "Кофейни", "note": "Проверить титры"}
        ).json()
        route = "media/collections/" + group["id"]
        update = {**spec, "name": "Кафе", "note": "Громкость", "revision": 1}
        assert c.put(route, json=update).is_success and c.put(route, json=update).status_code == 409
    with client(path) as c:
        assert c.delete(f"media/reports/{first}?revision=1").is_success
        group = c.get("media/collections").json()[0]
        assert group["name"] == "Кафе" and group["note"] == "Громкость"
        assert group["revision"] == 3 and group["report_ids"] == [other, again]
        assert c.delete(route + "?revision=2").status_code == 409
        assert c.delete(route + "?revision=3").is_success
        assert c.get("media/collections").json() == [] and len(c.get("media/reports").json()) == 2


def test_comparison_repeats_recommendations_only_when_supported(media, workdir, monkeypatch):
    from backend.media.audio import Jump

    async def missing_lufs(*args):
        data = await sound(*args)
        data.lufs = None if args[0].stat().st_size == len(MOVIE) else -21
        data.jumps = [Jump(time=5, from_db=-20, to_db=-10)]
        return data

    monkeypatch.setattr(service, "measure", missing_lufs)
    with client(workdir / "repeats.sqlite3") as c:
        keys = [analyze(c, upload(c, body))["summary"]["id"] for body in (MOVIE, MOVIE + b"2")]
        comparison = c.post("media/compare", json={"report_ids": keys}).json()
        assert comparison["loudness_range"] is None
        assert comparison["rows"][0]["lufs"] is None and comparison["rows"][1]["lufs"] == -21
        issue = next(row for row in comparison["issues"] if row["name"] == "Перепад уровня")
        assert issue["references"] == dict.fromkeys(keys, 5) and issue["recommendation"]
        assert all(row["layout"] is None and not row["frames"] for row in comparison["rows"])

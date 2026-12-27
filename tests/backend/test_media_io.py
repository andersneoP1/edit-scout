import asyncio
import hashlib
import json
import sys
from types import SimpleNamespace
from urllib.parse import quote

import pytest

from backend.local.ollama import LocalError
from backend.local.settings import LocalStore
from backend.media import probe, process, uploads
from backend.media.uploads import Uploads
from tests.backend.test_ollama import client

MOVIE = b"\0\0\0\x20ftypisom" + b"0" * 48
FILE_HEADERS = {"X-File-Name": quote("Сцена 1.MP4"), "Content-Type": "application/octet-stream"}


def metadata():
    return {
        "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "duration": "20.1", "start_time": 0},
        "streams": [
            {"codec_type": "video", "disposition": {"attached_pic": 1}},
            {
                "index": 1,
                "codec_type": "video",
                "width": 1280,
                "height": 720,
                "codec_name": "h264",
                "avg_frame_rate": "0/0",
                "r_frame_rate": "30000/1001",
                "side_data_list": [{"rotation": -90}],
            },
            {
                "index": 2,
                "codec_type": "audio",
                "codec_name": "aac",
                "start_time": "0.4",
                "channels": 2,
                "sample_rate": "48000",
            },
        ],
    }


async def fake_probe(path):
    return probe.parse(metadata(), path.stat().st_size, path.suffix)


def test_probe_validates_streams_and_display_dimensions():
    media = metadata()
    info = probe.parse(media, 213, ".mp4")
    assert (info.width, info.height, info.aspect, info.rotation) == (720, 1280, "9:16", 270)
    assert info.orientation == "vertical" and info.video_index == 1 and info.fps == 29.97
    assert (
        info.duration,
        info.audio_offset,
        info.audio_codec,
        info.channels,
        info.sample_rate,
    ) == (20.1, 0.4, "aac", 2, 48000)
    media["streams"].pop()
    video = media["streams"][1]
    video.update(sample_aspect_ratio="9:16", r_frame_rate="N/A", duration="22.4")
    info = probe.parse(media, 213, ".mov")
    assert info.orientation == "square" and info.fps is None and info.duration == 22.4
    assert not info.audio and info.audio_index is None and info.audio_codec is None
    with pytest.raises(LocalError, match="расширению"):
        probe.parse(media, 123, ".mkv")
    media["format"]["duration"] = "NaN"
    video["duration"] = None
    with pytest.raises(LocalError, match="длительность"):
        probe.parse(media, 123, ".mov")
    video.update(duration=7, width=10**6)
    with pytest.raises(LocalError, match="мегапикселей"):
        probe.parse(media, 123, ".mov")
    media["streams"].pop()
    with pytest.raises(LocalError, match="видеодорожку"):
        probe.parse(media, 123, ".mov")


@pytest.mark.parametrize("result", [b"{}", b"not json", json.dumps(metadata()).encode()])
def test_reject_broken_decoder_result(workdir, monkeypatch, result):
    path = workdir / "video.mp4"
    path.write_bytes(MOVIE)

    async def respond(args, **kw):
        assert "-protocol_whitelist" in args and "file" in args
        return result if args[0] == "ffprobe" else b""

    monkeypatch.setattr(process, "executable", lambda name: name)
    monkeypatch.setattr(probe, "output", respond)
    with pytest.raises(LocalError):
        asyncio.run(probe.inspect_file(path))


@pytest.mark.parametrize(
    "name",
    [
        "",
        "x.m3u8",
        "../1.mp4",
        r"c:\1.mov",
        "https://example.com/a.mp4",
        "file:a.mp4",
        "a\n.mp4",
        "\u202eb.webm",
    ],
)
def test_reject_paths_urls_controls_and_playlists(name):
    with pytest.raises(LocalError):
        uploads.safe_name(quote(name))


def test_local_upload_endpoints_and_scope(workdir, monkeypatch):
    monkeypatch.setattr(uploads, "inspect_file", fake_probe)
    with client(workdir / "x.db") as c:
        folder = c.app.state.uploads.directory
        assert c.get("media/tools").json()["enabled"] is False
        assert c.post("media/uploads", json={"url": "https://example.com/post"}).status_code == 409

        def send(body, **headers):
            return c.post("media/uploads", content=body, headers={**FILE_HEADERS, **headers})

        assert send(MOVIE, **{"X-EditScout": "live"}).status_code == 403
        for data in (b"", b"small", b"#EXTM3U\nhttp://example.com/"):
            assert send(data).status_code == 409
        assert not list(folder.glob("*"))
        first = send(MOVIE).json()
        other = send(MOVIE).json()
        assert first["name"] == "Сцена 1.MP4" and "path" not in first
        assert first["token"] != other["token"]
        assert first["digest"] == other["digest"] == hashlib.sha256(MOVIE).hexdigest()
        item = c.app.state.uploads.get(first["token"])
        assert item.path.name == first["token"] + ".mp4"
        item.reserved = True
        assert c.delete("media/uploads/" + first["token"]).status_code == 409
        item.reserved = False
        assert c.delete("media/uploads/" + first["token"]).is_success and not item.path.exists()
        assert c.delete("media/uploads/" + first["token"]).is_success
        assert len(list(folder.glob("*"))) == 1
    assert not list(folder.glob("*"))


def test_copy_cleanup_after_expiry_interrupt_restart_and_no_space(workdir, monkeypatch):
    monkeypatch.setattr(uploads, "inspect_file", fake_probe)
    store = LocalStore(workdir / "x.db")
    storage = Uploads(store, workdir)

    async def chunks():
        for part in (MOVIE[:4], b"", MOVIE[4:10], MOVIE[10:]):
            yield part

    async def main():
        for size in (4, 200):
            with pytest.raises(LocalError):
                await storage.receive(chunks(), "test.mp4", size)
        assert not list(storage.directory.iterdir())
        event = asyncio.Event()

        async def stopped():
            yield MOVIE
            event.set()
            await asyncio.sleep(5)

        task = asyncio.create_task(storage.receive(stopped(), "test.mp4", len(MOVIE)))
        await event.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not storage.receiving and not list(storage.directory.iterdir())
        item = await storage.receive(chunks(), "test.mp4", len(MOVIE))
        item.expires = 0
        with pytest.raises(LocalError, match="заново"):
            storage.get(item.token)
        assert not item.path.exists()
        original = storage.directory / "test.mp4"
        original.write_bytes(MOVIE)
        with pytest.raises(LocalError):
            storage._discard("test", original)
        last = await storage.receive(chunks(), "test.mp4", len(MOVIE))
        with store.transaction() as db:
            db.put("uploads", "test", ".mp4")
            db.put("uploads", "0" * 32, [])
        Uploads(store, workdir)
        assert not last.path.exists() and original.read_bytes() == MOVIE
        monkeypatch.setattr(uploads.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
        with pytest.raises(LocalError, match="места"):
            await storage.receive(chunks(), "test.mp4", len(MOVIE))
        assert list(storage.directory.iterdir()) == [original]

    try:
        asyncio.run(main())
    finally:
        store.close()


def test_subprocess_limits_exit_timeout_and_cancellation(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "fake")
    assert "YOUTUBE_API_KEY" not in process.environment()

    async def main():
        async def call(code, **options):
            return await process.output([sys.executable, "-c", code], **options)

        assert (await call("print('ok')")).strip() == b"ok"
        with pytest.raises(LocalError, match="слишком много"):
            await call("print('t'*10000)", limit=12)
        with pytest.raises(LocalError, match="кодек"):
            await call("raise SystemExit(3)")
        with pytest.raises(LocalError, match="время"):
            await call("import time; time.sleep(3)", timeout=0.1)
        assert not process.ACTIVE
        job = asyncio.create_task(call("import time; time.sleep(3)"))
        async with asyncio.timeout(2):
            while not process.ACTIVE:
                await asyncio.sleep(0.01)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
        assert not process.ACTIVE

    asyncio.run(main())

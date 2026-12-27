import hashlib
from io import BytesIO
from types import SimpleNamespace

import pytest

from backend.media import tools
from scripts import install_media


def test_optional_tools_do_not_require_network(workdir, monkeypatch):
    monkeypatch.setattr(tools, "MODELS", workdir)
    monkeypatch.setattr(tools, "BIN", workdir)
    monkeypatch.setattr(tools.shutil, "which", lambda _: None)
    monkeypatch.setattr(tools, "version", lambda _: None)
    state = tools.available()
    assert (
        not state["ffmpeg"]
        and not state["ffprobe"]
        and not state["models"]
        and not state["whisper"]
    )
    folder = tools.model_path("base")
    folder.mkdir()
    for name in tools.FILES:
        (folder / name).write_bytes(b"test")
    assert tools.available()["models"] == ["base"]
    with pytest.raises(ValueError):
        tools.model_path("../")
    with pytest.raises(ValueError):
        tools.executable("shell")


def test_media_download_checks_space_digest_and_existing_file(workdir, monkeypatch):
    path = workdir / "file.bin"
    checksum = hashlib.sha256(b"safe").hexdigest()
    monkeypatch.setattr(install_media.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    with pytest.raises(SystemExit, match="ГиБ"):
        install_media.download("test", path, checksum)
    monkeypatch.setattr(
        install_media.shutil, "disk_usage", lambda _: SimpleNamespace(free=3 * 1024**3)
    )
    monkeypatch.setattr(
        install_media.urllib.request, "urlopen", lambda *args, **kwargs: BytesIO(b"unsafe")
    )
    with pytest.raises(SystemExit, match="SHA-256"):
        install_media.download("test", path, checksum)
    assert not list(workdir.iterdir())
    monkeypatch.setattr(
        install_media.urllib.request, "urlopen", lambda *args, **kwargs: BytesIO(b"safe")
    )
    install_media.download("test", path, checksum)
    install_media.download("test", path, checksum)
    with pytest.raises(SystemExit, match="сохранён"):
        install_media.download("test", path, "other")
    assert path.read_bytes() == b"safe"

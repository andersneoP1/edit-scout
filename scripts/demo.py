"""Record only a disposable local database with synthetic notes."""

import socket
import subprocess
import sys
import time
from threading import Thread
from uuid import uuid4

import uvicorn

from backend.api import create_app
from backend.main import ROOT


def main():
    dist = ROOT / "frontend/dist"
    if not (dist / "index.html").exists():
        raise SystemExit("Build the frontend first")
    path = ROOT / ".runtime" / "tests" / f"{uuid4()}.sqlite"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        server = uvicorn.Server(uvicorn.Config(create_app(path, dist), log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 12
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("Demo server failed to start")
            return subprocess.run(
                ["node", "scripts/capture.mjs", url], cwd=ROOT, check=False
            ).returncode
        finally:
            server.should_exit = True
            thread.join(6)
            if not thread.is_alive():
                path.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())

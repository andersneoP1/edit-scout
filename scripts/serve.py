"""Own the listening socket and stop only on a per-run local file signal."""

import asyncio
import json
import os
import socket
import sys
from contextlib import contextmanager
from uuid import uuid4

import uvicorn

from backend.main import ROOT, app

RUNTIME = ROOT / ".runtime"
STATE = RUNTIME / "server.json"


@contextmanager
def exclusive():
    RUNTIME.mkdir(exist_ok=True)
    with (RUNTIME / "server.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


async def serve(port: int):
    with socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, timeout_graceful_shutdown=4))
        run = uuid4().hex
        stop = RUNTIME / (run + ".stop")
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started and not task.done():
                await asyncio.sleep(0.05)
            if server.started:
                info = {"pid": os.getpid(), "port": sock.getsockname()[1], "run": run}
                tmp = STATE.with_suffix(".tmp")
                tmp.write_text(json.dumps(info), encoding="utf-8")
                tmp.replace(STATE)
                while not task.done() and not stop.exists():
                    await asyncio.sleep(0.2)
                server.should_exit = True
            await task
        finally:
            STATE.unlink(missing_ok=True)
            stop.unlink(missing_ok=True)


if __name__ == "__main__":
    with exclusive():
        asyncio.run(serve(int(sys.argv[1])))

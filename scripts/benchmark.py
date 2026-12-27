"""Воспроизводимые локальные измерения без доступа к рабочей базе и YouTube."""

import asyncio
import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
HTTP = build_opener(ProxyHandler({}))


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 2)


def timings(call, n):
    samples = []
    for _ in range(n):
        start = time.perf_counter()
        call()
        samples.append(elapsed(start))
    return statistics.median(samples)


async def serve(folder, port):
    import uvicorn

    from backend.api import create_app
    from tests.stand import MemoryVault, http, respond

    (folder / "worker").write_text(str(os.getpid()))
    app = create_app(
        folder / "demo.sqlite",
        DIST,
        vault=MemoryVault(),
        environment={},
        transport=http.MockTransport(respond),
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not task.done() and not (folder / "stop").exists():
        await asyncio.sleep(0.05)
    server.should_exit = True
    await task


def measure():
    from backend.live.store import LiveStore

    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        folder = Path(directory)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        url = f"http://127.0.0.1:{port}"

        def api(name, body=None):
            req = Request(
                url + "/api/" + name,
                data=json.dumps(body).encode() if body else None,
                headers={"X-EditScout": "demo", "Content-Type": "application/json"},
            )
            with HTTP.open(req, timeout=10) as response:
                return response.read()

        start = time.perf_counter()
        proc = subprocess.Popen([sys.executable, "-m", "scripts.benchmark", directory, str(port)])
        try:
            while True:
                try:
                    info = json.loads(api("health"))
                    break
                except URLError:
                    if elapsed(start) > 20000 or proc.poll() is not None:
                        raise
                    time.sleep(0.02)
            print("Version", info["version"], "start_ms", elapsed(start))
            print("dist_bytes", sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file()))
            print(
                "js_css_bytes",
                sum(p.stat().st_size for p in DIST.glob("assets/*") if p.suffix in {".js", ".css"}),
            )
            js = """
            import { chromium } from 'playwright'
            const browser = await chromium.launch()
            try {
              for (let i=0; i<5; i++) {
                const page=await browser.newPage({viewport:{width:1440,height:900}})
                await page.goto(process.argv[1])
                await page.locator('.count').waitFor({state:'visible', timeout:10000})
                console.log('main_ms', await page.evaluate(async()=>{await document.fonts.ready;return Math.round(performance.now())}))
                await page.close()
              }
            } finally {await browser.close()}
            """
            subprocess.run(
                ["node", "--input-type=module", "-e", js, url], cwd=ROOT / "frontend", check=True
            )
            print("workspace_ms", timings(lambda: api("workspace"), 9))
            print("live_workspace_ms", timings(lambda: api("live/workspace"), 9))
            print("demo_ms", timings(lambda: api("search", {"filters": {}}), 3))
            pid = int((folder / "worker").read_text())
            if sys.platform == "win32":
                rss = subprocess.check_output(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-Command",
                        f"(Get-Process -Id {pid}).WorkingSet64",
                    ]
                )
                print("idle_rss_bytes", int(rss))
            else:
                print("idle_rss_pages", Path(f"/proc/{pid}/statm").read_text().split()[1])
            db = LiveStore(folder / "bench.sqlite")

            def put():
                with db.transaction() as tx:
                    tx.put("test", "item", {"note": "Проверка", "saved": True})

            try:
                print("sqlite_write_ms", timings(put, 51))
                print("sqlite_read_ms", timings(lambda: db.get("test", "item"), 51))
            finally:
                db.close()
        finally:
            (folder / "stop").touch()
            proc.wait(timeout=20)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        asyncio.run(serve(Path(sys.argv[1]), int(sys.argv[2])))
    else:
        measure()

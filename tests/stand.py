"""Только для Playwright. Нет доступа к ключам Windows, окружению и сети API."""

from pathlib import Path
from uuid import uuid4

import httpx2 as http
from fastapi.responses import HTMLResponse

from backend.api import create_app

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"


class MemoryVault:
    value = None

    def read(self):
        return self.value

    def save(self, key):
        self.value = key

    def remove(self):
        self.value = None


def respond(request):
    if request.headers.get("X-Goog-Api-Key") != "stand-pass":
        return http.Response(400, json={"error": {"details": [{"reason": "API_KEY_INVALID"}]}})
    if request.url.path.endswith("/i18nLanguages"):
        return http.Response(200, json={"items": [{"id": "ru"}]})
    return http.Response(400, json={})


def build():
    app = create_app(
        ROOT / ".runtime" / "tests" / f"{uuid4()}.sqlite",
        DIST,
        environment={},
        vault=MemoryVault(),
        transport=http.MockTransport(respond),
    )

    @app.middleware("http")
    async def badge(request, call_next):
        if request.url.path in ("/", "/index.html"):
            html = (DIST / "index.html").read_text(encoding="utf8")
            style = """<style>
            body::after, dialog[open]::after{content:"Тестовый стенд · Синтетические данные";position:fixed;z-index:9999;bottom:0;left:50%;transform:translateX(-50%);pointer-events:none;white-space:nowrap;color:#fff;font:600 11px/18px Arial;background:#5937a5;border-radius:6px 6px 0 0;padding:0 10px}
            @media(max-width:760px){body::after, dialog[open]::after{top:0;bottom:auto;border-radius:0 0 6px 6px}}
            </style>"""
            return HTMLResponse(html.replace("</head>", style + "</head>"))
        return await call_next(request)

    return app


app = build()

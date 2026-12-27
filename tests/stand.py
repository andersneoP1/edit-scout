"""Только для Playwright. Нет доступа к ключам Windows, окружению и сети API."""

from pathlib import Path
from uuid import uuid4

import httpx2 as http
from fastapi.responses import HTMLResponse

from backend.api import create_app
from tests.ollama_stand import ollama_response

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
    method = request.url.path.rsplit("/", 1)[-1]
    params = request.url.params
    examples = [
        (
            "Открываем кофейню во дворе. Первые полгода",
            "Дело по соседству",
            "Как мы выбрали помещение, спланировали первые закупки и нашли постоянных гостей.",
        ),
        (
            "Разговор с обжарщиком о выборе зерна",
            "Городские истории",
            "Интервью о работе маленького цеха и привычках гостей.",
        ),
        (
            "Мой первый бизнес. Ошибки при запуске",
            "Среда практиков",
            "Что я поменяла бы в работе команды, если бы начинала сегодня.",
        ),
        (
            "От эскиза до первой чашки кофе",
            "Мастерская идей",
            "Разбираем проект и планировку небольшой кофейни.",
        ),
    ]

    def snippet(i):
        title, name, desc = examples[i]
        return {
            "title": title,
            "channelId": f"channel{i}",
            "channelTitle": name,
            "description": desc,
            "publishedAt": f"2026-04-0{i + 1}T12:00:00Z",
            "thumbnails": {"medium": {"url": f"https://stand.ytimg.com/cover{i}"}},
        }

    if method == "search":
        indices = [3] if params.get("pageToken") else [0, 1, 2]
        data = {
            "items": [
                {"snippet": snippet(i), "id": {"videoId": f"standclip0{i}"}}
                for i in indices[: int(params["maxResults"])]
            ]
        }
        if len(indices) > 1:
            data["nextPageToken"] = "next"
        return http.Response(200, json=data)
    items = []
    for identifier in params["id"].split(","):
        i = int(identifier[-1])
        if method == "videos":
            items.append(
                {
                    "id": identifier,
                    "snippet": snippet(i),
                    "status": {"embeddable": i != 1, "madeForKids": i == 3},
                    "contentDetails": {"duration": f"PT{12 + i}M35S"},
                    "statistics": {"viewCount": str(1450 + 521 * i)},
                }
            )
        elif method == "channels":
            items.append(
                {
                    "id": identifier,
                    "snippet": {
                        "title": examples[i][1],
                        "customUrl": f"@stand{i}",
                        "thumbnails": {"default": {"url": f"https://stand.ytimg.com/portrait{i}"}},
                    },
                    "statistics": {
                        "hiddenSubscriberCount": i == 1,
                        "subscriberCount": str(5820 + i * 310),
                    },
                }
            )
    return http.Response(200, json={"items": items})


def build(*, local_models=False):
    app = create_app(
        ROOT / ".runtime" / "tests" / f"{uuid4()}.sqlite",
        DIST,
        environment={},
        vault=MemoryVault(),
        transport=http.MockTransport(respond),
        ollama_transport=None if local_models else http.MockTransport(ollama_response),
    )

    @app.middleware("http")
    async def badge(request, call_next):
        if request.url.path in ("/", "/index.html"):
            html = (DIST / "index.html").read_text(encoding="utf8")
            style = """<style>
            body::after, dialog[open]::after{content:"Тестовый стенд · Синтетические данные";position:fixed;z-index:9999;bottom:0;left:50%;transform:translateX(-50%);pointer-events:none;white-space:nowrap;color:#fff;font:600 11px/18px Arial;background:#5937a5;border-radius:6px 6px 0 0;padding:0 10px}
            @media(max-width:820px){body::after, dialog[open]::after{top:0;bottom:auto;border-radius:0 0 6px 6px}}
            </style>"""
            return HTMLResponse(html.replace("</head>", style + "</head>"))
        return await call_next(request)

    return app


app = build()

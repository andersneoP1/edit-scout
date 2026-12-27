import asyncio
import csv
import io
import json
import time
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Literal, get_args

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import VERSION
from .domain import Filters, Format, Language, Model, Quality, Settings, State, Status, Topic
from .fixtures.provider import DemoProvider
from .live.credentials import CredentialStore
from .live.library import QueryLibrary
from .live.provider import YouTubeProvider
from .live.quota import LiveError, QuotaManager
from .live.routes import router as live_router
from .live.scheduler import SearchScheduler
from .live.search import YouTubeSearchService
from .live.store import LiveStore
from .live.youtube import YouTubeApiClient
from .local.ollama import LocalError, OllamaProvider
from .local.routes import router as local_router
from .local.service import InferenceService
from .local.settings import LocalStore
from .media.routes import router as media_router
from .media.service import AnalysisService
from .media.uploads import Uploads
from .ports import ContentAnalyzer, ScoringService, SearchService, SocialProvider
from .scoring import DemoAnalyzer, DemoScoring
from .search import DemoSearch, evaluate
from .storage import History, Preferences, Preset, SqlCandidates, initialize, reset


class Dependencies:
    provider: SocialProvider = DemoProvider()
    analyzer: ContentAnalyzer = DemoAnalyzer()
    scoring: ScoringService = DemoScoring()
    search: SearchService = DemoSearch()


class Selection(Model):
    ids: list[str] = Field(min_length=1, max_length=150)


class Change(Selection):
    saved: bool | None = None
    favorite: bool | None = None
    viewed: bool | None = None
    excluded: bool | None = None
    note: str | None = Field(None, max_length=4000)
    status: Status | None = None

    @model_validator(mode="after")
    def at_least_one(self):
        if len(self.model_dump(exclude_none=True)) < 2:
            raise ValueError("Выберите действие")
        return self


class NamedPreset(Model):
    name: str = Field(min_length=1, max_length=50)
    filters: Filters


class Reset(Model):
    confirm: Literal[True]


class Search(Model):
    filters: Filters
    simulate_error: bool = False


def preferences(session: Session):
    return Settings.model_validate(session.get(Preferences, 1).data)


def session_for(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


Database = Annotated[Session, Depends(session_for)]


def csv_field(value: str):
    # Keep user notes as plain text in spreadsheet software.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def create_app(
    path: Path,
    dist: Path | None = None,
    delay: float = 0.32,
    services: Dependencies | None = None,
    *,
    transport=None,
    ollama_transport=None,
    vault=None,
    environment=None,
):
    services = services or Dependencies()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = initialize(path, services.provider)
        app.state.local = InferenceService(
            OllamaProvider(ollama_transport), LocalStore(path), with_gpu=ollama_transport is None
        )
        app.state.uploads = Uploads(app.state.local.store)
        app.state.uploads.start()
        app.state.media = AnalysisService(app.state.local, app.state.uploads)
        app.state.live = LiveStore(path)
        app.state.quota = QuotaManager(app.state.live)
        app.state.youtube = YouTubeApiClient(app.state.quota, transport)
        app.state.credentials = CredentialStore(
            app.state.live, app.state.youtube, vault, environment
        )
        app.state.library = QueryLibrary()
        app.state.jobs = YouTubeSearchService(
            app.state.live,
            app.state.credentials,
            app.state.quota,
            YouTubeProvider(app.state.youtube),
        )
        app.state.scheduler = SearchScheduler(
            app.state.jobs, app.state.library, local=app.state.local
        )
        app.state.scheduler.start()
        app.state.searching = False
        try:
            yield
        finally:
            await app.state.scheduler.close()
            await app.state.jobs.stop()
            await app.state.uploads.close()
            await app.state.local.close()
            await app.state.youtube.close()
            app.state.live.close()
            app.state.engine.dispose()

    app = FastAPI(
        title="EditScout", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver", "player.localhost"],
    )

    @app.exception_handler(LiveError)
    async def live_failure(request: Request, exc: LiveError):
        return JSONResponse({"detail": exc.code}, 409)

    @app.exception_handler(LocalError)
    async def local_failure(request: Request, exc: LocalError):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "Проверьте переданные параметры"}, 422)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Сторонняя библиотека IFrame API работает на отдельном origin без доступа к API.
        if request.url.hostname == "player.localhost":
            if request.method != "GET" or request.url.path not in {
                "/yt-player.html",
                "/yt-player.js",
            }:
                return Response(status_code=403)
            response = await call_next(request)
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; base-uri 'none'; form-action 'none'; "
                "frame-ancestors http://127.0.0.1:* http://localhost:*; "
                "script-src 'self' https://www.youtube.com; style-src 'unsafe-inline'; "
                "frame-src https://www.youtube-nocookie.com https://www.youtube.com"
            )
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response
        origin = request.headers.get("origin")
        expected = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if origin and origin != expected or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Недопустимый источник запроса"}, 403)
        if request.method not in {"GET", "HEAD"}:
            mode = "live" if request.url.path.startswith("/api/live/") else "demo"
            if request.url.path.startswith("/api/local/"):
                mode = "local"
            if request.headers.get("x-editscout") != mode:
                return JSONResponse({"detail": "Запрос отклонён"}, 403)
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; "
            "img-src 'self' https://*.ytimg.com https://*.ggpht.com https://*.googleusercontent.com; "
            "media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-src https://www.youtube.com https://www.youtube-nocookie.com http://player.localhost:*; connect-src 'self'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def candidates(db: Session):
        return evaluate(
            SqlCandidates(db), services.analyzer, services.scoring, preferences(db).weights
        )

    @app.get("/api/health")
    def health():
        return {"app": "EditScout", "version": VERSION, "mode": "demo"}

    @app.get("/api/workspace")
    def workspace(db: Database):
        settings = preferences(db)
        people = candidates(db)
        return {
            "settings": settings,
            "defaults": Settings(),
            "version": VERSION,
            "choices": {
                "topic": get_args(Topic),
                "format": get_args(Format),
                "language": get_args(Language),
                "quality": get_args(Quality),
                "status": get_args(Status),
            },
            "people": people,
            "results": services.search.find(people, settings.filters, date.today()),
            "presets": list(db.scalars(select(Preset).order_by(Preset.id.desc()))),
            "history": list(db.scalars(select(History).order_by(History.id.desc()))),
        }

    @app.patch("/api/candidates")
    def change(body: Change, db: Database):
        repo = SqlCandidates(db)
        states = {c.id: s for c, s in repo.all()}
        updates = {}
        patch = body.model_dump(exclude={"ids"}, exclude_none=True)
        for key in set(body.ids):
            if key not in states:
                raise HTTPException(404, "Автор не найден")
            state = State.model_validate(states[key].model_dump() | patch)
            if body.status:
                state.viewed = body.status != "Новый"
            elif body.viewed and state.status == "Новый":
                state.status = "Просмотрен"
            elif body.viewed is False:
                state.status = "Новый"
            updates[key] = state
        repo.save(updates)
        db.commit()
        return updates

    @app.post("/api/export")
    def export(body: Selection, db: Database):
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(
            [
                "Имя",
                "Псевдоним",
                "Платформа",
                "Тематика",
                "Подписчики",
                "Средние просмотры",
                "Монтаж",
                "Соответствие",
                "Статус",
                "Избранное",
                "Демо-контакт",
                "Заметка",
            ]
        )
        rows = {p.creator.id: p for p in candidates(db) if p.state.saved}
        for key in dict.fromkeys(body.ids):
            if key not in rows:
                raise HTTPException(422, "Выгружать можно только авторов из базы")
            p = rows[key]
            c = p.creator
            writer.writerow(
                [
                    c.name,
                    c.username,
                    c.platform,
                    c.topic,
                    c.followers,
                    c.views,
                    p.analysis.editing,
                    p.match.score,
                    p.state.status,
                    "Да" if p.state.favorite else "Нет",
                    c.contact or "",
                    csv_field(p.state.note),
                ]
            )
        return Response(
            buffer.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="editscout.csv"'},
        )

    @app.post("/api/presets")
    def add_preset(body: NamedPreset, db: Database):
        row = Preset(name=body.name, filters=body.filters.model_dump(mode="json"))
        db.add(row)
        try:
            db.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "Такой пресет уже есть") from exc
        db.refresh(row)
        return row

    @app.delete("/api/presets/{key}")
    @app.delete("/api/history/{key}")
    def remove(key: int, request: Request, db: Database):
        row = db.get(Preset if request.url.path.startswith("/api/presets/") else History, key)
        if row is None:
            raise HTTPException(404, "Запись не найдена")
        db.delete(row)
        db.commit()
        return {"id": key}

    @app.put("/api/settings")
    def configure(settings: Settings, db: Database):
        db.get(Preferences, 1).data = settings.model_dump(mode="json")
        db.commit()
        return settings

    @app.post("/api/reset")
    def clear(body: Reset, db: Database):
        if app.state.searching:
            raise HTTPException(409, "Сначала остановите поиск")
        reset(db, services.provider)
        db.commit()
        return {"ok": True}

    @app.post("/api/search")
    async def search(body: Search, request: Request):
        if app.state.searching:
            raise HTTPException(409, "Поиск уже идёт")
        app.state.searching = True

        async def stream():
            started = time.monotonic()
            try:
                with Session(app.state.engine) as db:
                    people = candidates(db)
                ids = services.search.find(people, body.filters, date.today())
                found = set(ids)
                # Report actual prefixes of the evaluated snapshot. Only completed jobs enter history.
                for stage in range(7):
                    if await request.is_disconnected():
                        return
                    if stage == 3 and body.simulate_error:
                        yield json.dumps({"error": "Демонстрационная ошибка анализа"}) + "\n"
                        return
                    count = len(people) * stage // 6
                    yield (
                        json.dumps(
                            {
                                "stage": stage,
                                "total": len(people),
                                "processed": count,
                                "found": sum(p.creator.id in found for p in people[:count]),
                            }
                        )
                        + "\n"
                    )
                    await asyncio.sleep(delay)
                if await request.is_disconnected():
                    return
                with Session(app.state.engine) as db:
                    entry = History(
                        created=datetime.now(UTC).isoformat(),
                        filters=body.filters.model_dump(mode="json"),
                        count=len(ids),
                        duration=round(1000 * (time.monotonic() - started)),
                    )
                    db.add(entry)
                    db.commit()
                    yield (
                        json.dumps(
                            {
                                "ids": ids,
                                "history": {
                                    "id": entry.id,
                                    "created": entry.created,
                                    "filters": entry.filters,
                                    "count": entry.count,
                                    "duration": entry.duration,
                                },
                            }
                        )
                        + "\n"
                    )
            finally:
                app.state.searching = False

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    app.include_router(live_router)
    app.include_router(local_router)
    app.include_router(media_router)
    if dist is not None and dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app

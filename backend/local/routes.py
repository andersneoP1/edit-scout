"""Общее локальное пространство не зависит от подключения YouTube."""

from typing import Literal

from fastapi import APIRouter, Request, Response

from .diagnostics import diagnose, test_image
from .ollama import LocalError
from .queries import QueryRequest, Suggestions, generate_queries
from .resources import PROFILES
from .service import ModelTask
from .settings import AISettings

router = APIRouter(prefix="/api/local")


@router.get("/settings")
async def read(request: Request):
    return request.app.state.local.store.settings()


@router.put("/settings")
async def configure(request: Request, settings: AISettings):
    service = request.app.state.local
    service.store.configure(settings)
    if not settings.enabled:
        await service.stop()
    return settings


@router.post("/check")
async def check(request: Request):
    service = request.app.state.local
    settings = service.store.settings()
    if not settings.enabled:
        raise LocalError("Локальный ИИ выключен.")
    return await service.provider.inspect(settings.model)


@router.get("/control.png")
async def image():
    return Response(test_image(), media_type="image/png")


@router.post("/test/{kind}")
async def test_model(request: Request, kind: Literal["text", "image"]):
    return await request.app.state.local.run(diagnose, kind)


@router.post("/queries")
async def query_preview(request: Request, spec: QueryRequest) -> Suggestions:
    return await request.app.state.local.run(generate_queries, spec)


@router.post("/stop")
async def stop(request: Request):
    await request.app.state.local.stop()
    return {"ok": True}


@router.get("/resources")
async def resources(request: Request):
    service = request.app.state.local
    return {
        "system": await service.monitor.read(),
        "profiles": PROFILES,
        "profile": service.store.settings().profile,
        "jobs": service.queue.records(),
    }


@router.get("/jobs")
async def jobs(request: Request):
    return request.app.state.local.queue.records()


@router.post("/jobs/{kind}", status_code=202)
async def submit(request: Request, kind: ModelTask, spec: QueryRequest | None = None):
    return request.app.state.local.submit(kind, spec).job


@router.get("/jobs/{key}")
async def job(request: Request, key: str):
    service = request.app.state.local
    data = service.store.get("jobs", key)
    if data is None:
        raise LocalError("Задание не найдено.")
    return {"job": data, "result": service.queue.result(key)}


@router.post("/jobs/{key}/cancel")
async def cancel(request: Request, key: str):
    return {"cancelled": await request.app.state.local.queue.cancel(key)}

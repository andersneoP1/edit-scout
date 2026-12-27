"""Общее локальное пространство не зависит от подключения YouTube."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Request, Response

from .diagnostics import diagnose, test_image
from .ollama import InferenceCancelled, LLMProvider, LocalError
from .queries import QueryRequest, Suggestions, generate_queries
from .settings import AISettings, LocalStore

router = APIRouter(prefix="/api/local")


class InferenceService:
    def __init__(self, provider: LLMProvider, store: LocalStore):
        self.provider = provider
        self.store = store
        self.task: asyncio.Task | None = None

    async def run(self, operation, *args):
        settings = self.store.settings()
        if not settings.enabled:
            raise LocalError("Включите локальный ИИ в настройках.")
        if self.task is not None:
            raise LocalError("Локальная модель занята. Завершите текущий запрос.")
        task = self.task = asyncio.create_task(operation(self.provider, settings, *args))
        try:
            return await task
        except asyncio.CancelledError:
            raise InferenceCancelled("Запрос отменён.") from None
        finally:
            self.task = None

    async def stop(self):
        task = self.task
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def close(self):
        await self.stop()
        await self.provider.close()
        self.store.close()


@router.get("/settings")
async def read(request: Request):
    return request.app.state.local.store.settings()


@router.put("/settings")
async def configure(request: Request, settings: AISettings):
    service = request.app.state.local
    if not settings.enabled:
        await service.stop()
    return service.store.configure(settings)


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

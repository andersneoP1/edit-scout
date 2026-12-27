"""Локальные файлы. Нет маршрута для чтения произвольного пути или удалённого адреса."""

import asyncio

from fastapi import APIRouter, Request
from starlette.requests import ClientDisconnect

from ..local.ollama import LocalError
from .tools import available

router = APIRouter(prefix="/api/local/media")


@router.get("/tools")
async def tools(request: Request):
    service = request.app.state.local
    settings = service.store.settings()
    values = await asyncio.to_thread(available)
    return {
        **values,
        "enabled": settings.enabled,
        "model": settings.model,
        "profile": settings.profile,
    }


@router.post("/uploads", status_code=201)
async def upload(request: Request):
    if request.headers.get("content-type") != "application/octet-stream":
        raise LocalError("Выберите локальный видеофайл.")
    size = request.headers.get("content-length", "")
    name = request.headers.get("x-file-name", "")
    if not size.isdecimal() or len(size) > 18 or len(name) > 3200:
        raise LocalError("Нужно указать корректные параметры файла.")
    try:
        item = await request.app.state.uploads.receive(request.stream(), name, int(size))
        return item.public()
    except ClientDisconnect:
        raise LocalError("Передача файла прервана.") from None


@router.delete("/uploads/{token}")
async def release(request: Request, token: str):
    storage = request.app.state.uploads
    if token in storage.items:
        try:
            storage.remove(storage.get(token))
        except OSError:
            raise LocalError("Временный файл занят. Повторите удаление.") from None
    return {"ok": True}

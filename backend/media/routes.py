"""Локальные файлы. Нет маршрута для чтения произвольного пути или удалённого адреса."""

import asyncio

from fastapi import APIRouter, Request, Response
from starlette.requests import ClientDisconnect

from ..local.ollama import LocalError
from .comparison import Collections, Create, Edit, Selection, compare
from .export import TYPES, Kind, render
from .library import ALGORITHM, RecordId, ReportChange
from .rating import Weights
from .service import Start
from .tools import available

router = APIRouter(prefix="/api/local/media")


@router.get("/tools")
async def tools(request: Request):
    service = request.app.state.local
    settings = service.store.settings()
    values = await asyncio.to_thread(available)
    return {
        **values,
        "algorithm": ALGORITHM,
        "weights": Weights(),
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
        previous = await asyncio.to_thread(request.app.state.media.library.list, item.digest)
        return {**item.public(), "previous": previous}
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


@router.post("/uploads/{token}/jobs")
async def analyze(request: Request, token: RecordId, start: Start):
    return await request.app.state.media.submit(token, start)


@router.get("/reports")
async def history(request: Request):
    return await asyncio.to_thread(request.app.state.media.library.list)


@router.get("/reports/{key}")
async def report(request: Request, key: RecordId):
    return await asyncio.to_thread(request.app.state.media.library.read, key)


@router.patch("/reports/{key}")
async def update(request: Request, key: RecordId, change: ReportChange):
    return await asyncio.to_thread(request.app.state.media.library.update, key, change)


@router.delete("/reports/{key}")
async def delete(request: Request, key: RecordId, revision: int):
    await asyncio.to_thread(request.app.state.media.library.delete, key, revision)
    return {"ok": True}


@router.get("/collections")
async def groups(request: Request):
    return await asyncio.to_thread(Collections(request.app.state.media.library).list)


@router.post("/collections", status_code=201)
async def create_group(request: Request, body: Create):
    return await asyncio.to_thread(Collections(request.app.state.media.library).save, body)


@router.put("/collections/{key}")
async def edit_group(request: Request, key: RecordId, body: Edit):
    return await asyncio.to_thread(Collections(request.app.state.media.library).save, body, key)


@router.delete("/collections/{key}")
async def delete_group(request: Request, key: RecordId, revision: int):
    await asyncio.to_thread(Collections(request.app.state.media.library).delete, key, revision)
    return {"ok": True}


@router.post("/compare")
async def comparison(request: Request, body: Selection):
    return await asyncio.to_thread(compare, request.app.state.media.library, body)


@router.get("/reports/{key}/export/{kind}")
async def export_report(request: Request, key: RecordId, kind: Kind):
    def content():
        return render(request.app.state.media.library.read(key), kind)

    return Response(
        await asyncio.to_thread(content),
        media_type=TYPES[kind],
        headers={"Content-Disposition": f'attachment; filename="EditScout-{key[:10]}.{kind}"'},
    )

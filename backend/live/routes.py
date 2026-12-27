from fastapi import APIRouter, Request
from pydantic import Field, SecretStr

from .. import VERSION
from ..domain import Model
from .quota import Budget, LiveError
from .scheduler import Schedule
from .search import JobSpec

router = APIRouter(prefix="/api/live")


class KeyInput(Model):
    key: SecretStr | None = Field(default=None, max_length=256)
    use_env: bool = False


def connection(state):
    return {"connection": state.credentials.status(), "quota": state.quota.snapshot()}


@router.get("/connection")
async def status(request: Request):
    return connection(request.app.state)


@router.post("/connection/test")
@router.post("/connection/save")
async def check(request: Request, body: KeyInput):
    state = request.app.state
    save = request.url.path.endswith("/save")
    try:
        result = await state.credentials.check(body.key, save, body.use_env)
    except LiveError as exc:
        result = exc.code
    return {**connection(state), "result": result}


@router.delete("/connection")
async def disconnect(request: Request):
    state = request.app.state
    try:
        await state.credentials.disconnect()
        await state.jobs.stop()
    except LiveError as exc:
        return {**connection(state), "result": exc.code}
    return {**connection(state), "result": "missing"}


@router.put("/quota")
async def configure(request: Request, budget: Budget):
    request.app.state.quota.configure(budget)
    return connection(request.app.state)


@router.put("/schedule")
async def configure_schedule(request: Request, plan: Schedule):
    return await request.app.state.scheduler.configure(plan)


@router.get("/queries")
async def queries(request: Request):
    return request.app.state.library.ordered()


@router.post("/search")
async def start(request: Request, spec: JobSpec):
    if spec.mode == "auto":
        raise LiveError("parameters")
    return {"id": request.app.state.jobs.start(spec)}


@router.get("/results/{name}")
async def results(request: Request, name: str):
    return request.app.state.jobs.results(name)


@router.post("/page/{name}/{index}")
async def more(request: Request, name: str, index: int):
    return {"id": request.app.state.jobs.more(name, index)}


@router.post("/stop")
async def stop(request: Request):
    await request.app.state.jobs.stop()
    return {"stopped": True}


@router.delete("/history/{name}")
async def remove(request: Request, name: str):
    jobs = request.app.state.jobs
    if jobs.active and jobs.active["id"] == name:
        raise LiveError("busy")
    with request.app.state.live.transaction() as db:
        db.delete("history", name)
        db.delete("results", name)
    return {"removed": True}


@router.get("/workspace")
async def workspace(request: Request):
    state = request.app.state
    access = connection(state)
    schedule = state.scheduler.read()
    with request.app.state.live.transaction() as r:
        return {
            "version": VERSION,
            "mode": "live",
            **access,
            "schedule": schedule,
            "active": state.jobs.active["id"] if state.jobs.active else None,
            "cached": [
                row[0] for row in r.execute("SELECT name FROM records WHERE kind='results'")
            ],
            "history": list(r.all("history").values()),
            "reviews": r.all("reviews"),
            "collections": r.all("collections"),
            "presets": list(r.all("presets").values()),
        }

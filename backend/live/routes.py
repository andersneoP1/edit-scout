from fastapi import APIRouter, Request
from pydantic import Field, SecretStr

from .. import VERSION
from ..domain import Model
from .quota import Budget, LiveError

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
    except LiveError as exc:
        return {**connection(state), "result": exc.code}
    return {**connection(state), "result": "missing"}


@router.put("/quota")
async def configure(request: Request, budget: Budget):
    request.app.state.quota.configure(budget)
    return connection(request.app.state)


@router.get("/workspace")
def workspace(request: Request):
    with request.app.state.live.transaction() as r:
        return {
            "version": VERSION,
            "mode": "live",
            "history": list(r.all("history").values()),
            "reviews": r.all("reviews"),
            "collections": r.all("collections"),
            "presets": list(r.all("presets").values()),
        }

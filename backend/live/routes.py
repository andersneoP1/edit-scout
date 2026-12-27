from fastapi import APIRouter, Request

from .. import VERSION

router = APIRouter(prefix="/api/live")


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

"""Личные решения не содержат полей YouTube. Связи с публикациями временные."""

from datetime import UTC, datetime
from typing import Literal, get_args

from fastapi import APIRouter, Request
from pydantic import Field

from ..domain import Model, Quality
from .quota import LiveError
from .search import JobSpec

router = APIRouter()

Editing = Literal["Отсутствует", "Низкое", "Среднее", "Высокое"]
Format = Literal["Говорящая голова", "Интервью", "Подкаст", "Влог", "Другое"]
Observation = Literal[
    "Длинные паузы",
    "Неровный звук",
    "Проблемы с субтитрами",
    "Неудачные склейки",
    "Недостаточно визуальных пояснений",
    "Затянутое вступление",
    "Подходит для коротких нарезок",
]
Decision = Literal["Подходит", "Не подходит", "Проверить позже"]
CHOICES = {
    "editing": get_args(Editing),
    "filming": get_args(Quality),
    "format": get_args(Format),
    "observations": get_args(Observation),
    "decision": get_args(Decision),
}


class Review(Model):
    editing: Editing | None = None
    filming: Quality | None = None
    format: Format | None = None
    observations: list[Observation] = Field(default_factory=list, max_length=7)
    decision: Decision | None = None
    note: str = Field(default="", max_length=4000)


class ReviewChange(Review):
    expected_decision: Decision | None = None


class Collection(Model):
    saved: bool
    favorite: bool


class Preset(Model):
    name: str = Field(min_length=1, max_length=50)
    spec: JobSpec


def personal(db):
    shelf = db.all("shelf")
    return {
        "choices": CHOICES,
        "reviews": db.all("reviews"),
        "viewed": list(db.all("viewed")),
        "collections": {
            key: {**entry, "item": shelf[key]}
            for key, entry in db.all("collections").items()
            if key in shelf
        },
        "presets": list(db.all("presets").values()),
    }


def cached(db, clip):
    data = db.get("clips", clip)
    if data:
        return data["item"], data["until"]
    for value, until in db.execute("SELECT name,expires FROM records WHERE kind='shelf'"):
        item = db.get("shelf", value)
        if item["clip"] == clip:
            return item, until
    raise LiveError("expired")


@router.put("/collection/{clip}")
async def collect(request: Request, clip: str, body: Collection):
    with request.app.state.live.transaction() as db:
        item, expires = cached(db, clip)
        author = item["author"]
        if not author:
            raise LiveError("parameters")
        if body.saved or body.favorite:
            db.put("collections", author, dict(body.model_dump(), clip=clip), expires)
            db.put("shelf", author, item, expires)
        else:
            db.delete("collections", author)
            db.delete("shelf", author)
    return {"ok": True}


@router.put("/viewed/{clip}")
async def view(request: Request, clip: str):
    with request.app.state.live.transaction() as db:
        _, expires = cached(db, clip)
        db.put("viewed", clip, True, expires)
    return {"ok": True}


def save_review(db, clip: str, body: Review):
    entry = {
        "source": "manual",
        "state": "manual_review",
        "updated": datetime.now(UTC).isoformat(),
        "values": body.model_dump(),
    }
    db.put("reviews", clip, entry)
    return entry


@router.patch("/review/{clip}")
async def change_review(request: Request, clip: str, body: ReviewChange):
    """При быстрой проверке не перезаписываем остальные поля и чужие решения."""
    changes = body.model_dump(exclude_unset=True, exclude={"expected_decision"})
    if not changes:
        raise LiveError("parameters")
    with request.app.state.live.transaction() as db:
        existing = db.get("reviews", clip)
        if not existing:
            cached(db, clip)
        values = Review.model_validate(existing["values"] if existing else {})
        if (
            "expected_decision" in body.model_fields_set
            and values.decision != body.expected_decision
        ):
            raise LiveError("changed")
        merged = Review.model_validate(values.model_dump() | changes)
        if merged == Review():
            db.delete("reviews", clip)
            return {"review": None}
        return {"review": save_review(db, clip, merged)}


@router.put("/review/{clip}")
async def review(request: Request, clip: str, body: Review):
    with request.app.state.live.transaction() as db:
        if not db.get("reviews", clip):
            cached(db, clip)
        save_review(db, clip, body)
    return {"ok": True}


@router.delete("/review/{clip}")
async def forget(request: Request, clip: str):
    with request.app.state.live.transaction() as db:
        db.delete("reviews", clip)
    return {"ok": True}


@router.put("/presets")
async def save(request: Request, body: Preset):
    if body.spec.mode != "topic":
        raise LiveError("parameters")
    with request.app.state.live.transaction() as db:
        db.put("presets", body.name.casefold(), body.model_dump(mode="json"))
    return {"ok": True}


@router.delete("/presets")
async def drop(request: Request, body: Preset):
    with request.app.state.live.transaction() as db:
        db.delete("presets", body.name.casefold())
    return {"ok": True}


@router.delete("/data")
async def clear(request: Request):
    state = request.app.state
    if state.jobs.active or state.scheduler.read()["plan"]["enabled"]:
        raise LiveError("busy")
    with state.live.transaction() as db:
        db.execute("DELETE FROM records WHERE kind NOT IN ('settings','quota','blocked')")
        db.delete("settings", "schedule")
    return {"ok": True}

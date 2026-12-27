from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal, Self
from zoneinfo import ZoneInfo

from pydantic import model_validator

from ..domain import Model, Percent
from .store import LiveStore

PACIFIC = ZoneInfo("America/Los_Angeles")
Mode = Literal["manual", "topic", "auto"]


class LiveError(Exception):
    """Only allow stable, non-sensitive codes through to the API."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Budget(Model):
    manual: Percent = 20
    topic: Percent = 25
    auto: Percent = 45
    reserve: Percent = 10

    @model_validator(mode="after")
    def validate_total(self) -> Self:
        if sum(self.model_dump().values()) != 100:
            raise ValueError("Сумма должна быть равна 100")
        return self


class QuotaManager:
    def __init__(self, store: LiveStore, now: Callable[[], datetime] | None = None):
        self.store = store
        self.now = now or (lambda: datetime.now(UTC))

    def configure(self, budget: Budget):
        with self.store.transaction() as db:
            db.put("settings", "budget", budget.model_dump())

    def _snapshot(self, db):
        today = self.now().astimezone(PACIFIC)
        day = today.date().isoformat()
        reset = (today + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        budget = db.get("settings", "budget", Budget().model_dump())
        used = db.get("quota", day, {"manual": 0, "topic": 0, "auto": 0, "other": 0})
        blocked = db.get("blocked", day, [])
        left = {k: max(0, budget[k] - used[k]) for k in ("manual", "topic", "auto")}
        total = sum(used[k] for k in left)
        remaining = 0 if "search" in blocked else max(0, 100 - total)
        return {
            "day": day,
            "reset": reset.isoformat(),
            "budget": budget,
            "used": used,
            "total": total,
            "remaining": remaining,
            "other_left": 0 if "other" in blocked else 10000 - used["other"],
            "left": {k: min(v, remaining) for k, v in left.items()},
            "blocked": blocked,
        }

    def snapshot(self):
        with self.store.transaction() as db:
            return self._snapshot(db)

    def consume(self, method: str, mode: Mode, auto_limit: int = 45, job: str | None = None):
        # BEGIN IMMEDIATE guards the last slot even for simultaneous callers.
        with self.store.transaction() as db:
            s = self._snapshot(db)
            used = s["used"]
            if method == "search":
                if not s["left"][mode] or (mode == "auto" and used[mode] >= auto_limit):
                    raise LiveError("quota")
                used[mode] += 1
            else:
                if s["other_left"] <= 0:
                    raise LiveError("quota")
                used["other"] += 1
            db.put("quota", s["day"], used)
            if job:
                entry = db.get("history", job)
                if entry:
                    entry["spent"]["search" if method == "search" else "other"] += 1
                    db.put("history", job, entry)

    def block(self, method: str):
        with self.store.transaction() as db:
            s = self._snapshot(db)
            kind = "search" if method == "search" else "other"
            db.put("blocked", s["day"], sorted(set(s["blocked"] + [kind])))

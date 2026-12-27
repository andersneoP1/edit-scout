"""Один локальный таймер. План пересчитывается от текущего времени."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Annotated, Self

from pydantic import Field, model_validator

from ..domain import Model
from .library import QuerySource
from .quota import LiveError
from .search import JobSpec, Options, Topics, YouTubeSearchService

Clock = Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]
Weekday = Annotated[int, Field(ge=0, le=6)]


class Schedule(Model):
    enabled: bool = False
    paused: bool = False
    topics: Topics = Field(default_factory=list)
    days: list[Weekday] = Field(default_factory=lambda: list(range(7)), min_length=1, max_length=7)
    start: Clock = "00:00"
    end: Clock = "00:00"
    interval: int = Field(60, ge=1, le=1440)
    count: int = Field(3, ge=1, le=25)
    limit: int = Field(45, ge=1, le=100)
    options: Options = Field(default_factory=Options)

    @model_validator(mode="after")
    def validate_schedule(self) -> Self:
        if (
            (self.enabled and not self.topics)
            or self.count > self.limit
            or len(set(self.days)) != len(self.days)
        ):
            raise ValueError("Проверьте параметры расписания")
        return self


def allowed(plan, local):
    clock = local.strftime("%H:%M")
    day = local.weekday()
    if plan.start == plan.end:
        return day in plan.days
    if plan.start < plan.end:
        return day in plan.days and plan.start <= clock < plan.end
    return (day in plan.days and clock >= plan.start) or (
        (day - 1) % 7 in plan.days and clock < plan.end
    )


def next_window(plan, start):
    current = start
    for _ in range(8 * 1440 + 1):
        if allowed(plan, current.astimezone()):
            return current
        current = current.replace(second=0, microsecond=0) + timedelta(minutes=1)
    raise LiveError("parameters")


class SearchScheduler:
    def __init__(self, jobs: YouTubeSearchService, source: QuerySource, now=None):
        self.jobs = jobs
        self.source = source
        self.store = jobs.store
        self.now = now or (lambda: datetime.now(UTC))
        self.task = None

    def read(self):
        data = self.store.get("settings", "schedule")
        if data:
            return data
        return {
            "plan": Schedule(topics=self.source.topics).model_dump(mode="json"),
            "next_run": None,
            "reason": None,
            "cursor": 0,
        }

    def save(self, data):
        with self.store.transaction() as db:
            db.put("settings", "schedule", data)
        return data

    def schedule(self, data, plan, reason=None):
        data.update(next_run=None, reason=reason)
        if plan.enabled and not plan.paused and not reason:
            due = self.now() + timedelta(minutes=plan.interval)
            snapshot = self.jobs.quota.snapshot()
            if (
                not snapshot["left"]["auto"]
                or snapshot["used"]["auto"] >= plan.limit
                or not snapshot["other_left"]
            ):
                due = max(due, datetime.fromisoformat(snapshot["reset"]).astimezone(UTC))
                data["reason"] = "quota"
            data["next_run"] = next_window(plan, due).isoformat()
        return self.save(data)

    async def configure(self, plan):
        if not set(plan.topics) <= set(self.source.topics):
            raise LiveError("parameters")
        data = self.read()
        if plan.enabled and not plan.paused:
            self.jobs.credentials.key()
        if not plan.enabled:
            plan.paused = False
        if plan.topics != data["plan"]["topics"]:
            data["cursor"] = 0
        data["plan"] = plan.model_dump(mode="json")
        self.schedule(data, plan)
        if (
            (not plan.enabled or plan.paused)
            and self.jobs.active
            and self.jobs.active["spec"]["mode"] == "auto"
        ):
            await self.jobs.stop()
        return self.read()

    def tick(self):
        data = self.read()
        plan = Schedule.model_validate(data["plan"])
        if not plan.enabled or plan.paused:
            return
        now = self.now()
        if not data["next_run"]:
            return
        if datetime.fromisoformat(data["next_run"]) > now:
            return
        if self.jobs.active or not allowed(plan, now.astimezone()):
            self.schedule(data, plan)
            return
        budget = self.jobs.quota.snapshot()
        phrases = self.source.ordered(plan.topics)
        if not phrases:
            self.schedule(data, plan, "parameters")
            return
        count = min(
            plan.count, len(phrases), budget["left"]["auto"], plan.limit - budget["used"]["auto"]
        )
        if count <= 0 or not budget["other_left"]:
            self.schedule(data, plan)
            return
        queries = [phrases[(data["cursor"] + i) % len(phrases)].text for i in range(count)]
        try:
            self.jobs.start(
                JobSpec(mode="auto", queries=queries, topics=plan.topics, options=plan.options),
                auto_limit=plan.limit,
            )
        except LiveError as exc:
            self.schedule(data, plan, exc.code)
            return
        data["cursor"] = (data["cursor"] + count) % len(phrases)
        self.schedule(data, plan)

    async def loop(self):
        while True:
            self.tick()
            if self.jobs.active and self.jobs.active["spec"]["mode"] == "auto":
                name = self.jobs.active["id"]
                await asyncio.wait([self.jobs.task])
                job = self.store.get("history", name)
                data = self.read()
                plan = Schedule.model_validate(data["plan"])
                if job and job["status"] != "cancelled" and plan.enabled and not plan.paused:
                    self.schedule(
                        data,
                        plan,
                        job["error"]
                        if job["error"]
                        in {"invalid", "inactive", "restricted", "missing", "storage"}
                        else None,
                    )
            await asyncio.sleep(15)

    def start(self):
        data = self.read()
        if data["next_run"] and datetime.fromisoformat(data["next_run"]) <= self.now():
            self.schedule(data, Schedule.model_validate(data["plan"]))
        self.task = asyncio.create_task(self.loop())

    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

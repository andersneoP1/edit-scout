"""Один локальный таймер. План пересчитывается от текущего времени."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated, Self

from pydantic import Field, model_validator

from ..domain import Model
from ..local.ollama import InferenceCancelled, LocalError
from ..local.queries import QueryRequest, generate_queries
from .library import QuerySource
from .quota import LiveError
from .search import JobSpec, Options, Topics, YouTubeSearchService

Clock = Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]
Weekday = Annotated[int, Field(ge=0, le=6)]


class Schedule(Model):
    enabled: bool = False
    paused: bool = False
    use_ai: bool = False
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
    def __init__(self, jobs: YouTubeSearchService, source: QuerySource, now=None, *, local=None):
        self.local = local
        self.preparation: asyncio.Task | None = None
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
            data["cursor"] = data["ai_cursor"] = 0
        data["notice"] = None
        data["plan"] = plan.model_dump(mode="json")
        self.schedule(data, plan)
        if self.preparation and not self.preparation.done():
            self.preparation.cancel()
            await asyncio.gather(self.preparation, return_exceptions=True)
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
        if not plan.enabled or plan.paused or (self.preparation and not self.preparation.done()):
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
        if plan.use_ai:
            self.preparation = asyncio.create_task(self._prepare(data, plan, budget))
            return
        self._library(data, plan, count)

    def _library(self, data, plan, count):
        phrases = self.source.ordered(plan.topics)
        count = min(count, len(phrases))
        queries = [phrases[(data["cursor"] + i) % len(phrases)].text for i in range(count)]
        data["cursor"] = (data["cursor"] + count) % len(phrases)
        self._submit(data, plan, queries)

    async def _prepare(self, data, plan, budget):
        """Только названия тем из библиотеки. Кэш не содержит результатов YouTube."""
        cursor = data.get("ai_cursor", 0) % len(plan.topics)
        topic = plan.topics[cursor]
        lang = "en" if plan.options.relevanceLanguage == "en" else "ru"
        remaining = min(budget["left"]["auto"], plan.limit - budget["used"]["auto"])
        settings = self.local.store.settings()
        key = f"{budget['day']}:{topic}:{lang}:{settings.model}"
        pool = self.store.get("auto_pool", key, {"available": [], "used": []})
        notice = None
        cancelled = False
        try:
            if not settings.enabled:
                raise LocalError("Локальный ИИ выключен.")
            if not pool["available"]:
                if pool.get("retry", 0) > self.now().timestamp():
                    raise LocalError("Следующая попытка генерации отложена.")
                spec = QueryRequest(
                    topic=topic,
                    language=lang,
                    count=min(25, max(6, plan.count * 2), remaining),
                    avoid=pool["used"][-50:],
                )
                result = await self.local.run(generate_queries, spec)
                pool["available"] = [item.text for item in result.items]
        except InferenceCancelled:
            cancelled = True
        except LocalError as exc:
            if settings.enabled:
                pool["retry"] = self.now().timestamp() + 900
            notice = f"{exc} Для этого цикла выбрана локальная библиотека."
        # За время ответа мог измениться план, ключ, день квоты или статус поиска.
        if self.read() != data:
            return
        current = self.jobs.quota.snapshot()
        count = min(plan.count, current["left"]["auto"], plan.limit - current["used"]["auto"])
        if cancelled or self.local.store.settings() != settings:
            data["notice"] = "Генерация остановлена. Цикл пропущен."
            self.schedule(data, plan)
            return
        data["notice"] = notice
        if (
            current["day"] != budget["day"]
            or count <= 0
            or not current["other_left"]
            or self.jobs.active
            or not allowed(plan, self.now().astimezone())
        ):
            self.schedule(data, plan)
            return
        if notice:
            self._library(data, plan, count)
        else:
            queries = pool["available"][:count]
            data["ai_cursor"] = cursor + 1
            if self._submit(data, plan, queries):
                pool["used"].extend(queries)
                del pool["available"][:count]
        with self.store.transaction() as db:
            db.put("auto_pool", key, pool, time.time() + 86400)

    def _submit(self, data, plan, queries):
        try:
            self.jobs.start(
                JobSpec(mode="auto", queries=queries, topics=plan.topics, options=plan.options),
                auto_limit=plan.limit,
            )
        except LiveError as exc:
            self.schedule(data, plan, exc.code)
            return False
        self.schedule(data, plan)
        return True

    async def loop(self):
        while True:
            self.tick()
            if self.preparation:
                await asyncio.wait([self.preparation])
                if not self.preparation.cancelled() and self.preparation.exception():
                    data = self.read()
                    data["notice"] = "Ошибка подготовки фраз. Цикл пропущен."
                    self.schedule(data, Schedule.model_validate(data["plan"]))
                self.preparation = None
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
        if self.preparation:
            self.preparation.cancel()
            await asyncio.gather(self.preparation, return_exceptions=True)

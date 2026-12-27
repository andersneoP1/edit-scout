"""Одно активное задание на экземпляр EditScout, включая фоновые запуски."""

import asyncio
import time
from datetime import UTC, datetime
from typing import Annotated, Self
from uuid import uuid4

from pydantic import Field, model_validator

from ..domain import Model
from .library import query_key
from .provider import Options, PageDetails, YouTubeProvider
from .quota import LiveError, Mode
from .youtube import Cost

Text = Annotated[str, Field(min_length=1, max_length=200)]
Topics = Annotated[list[Annotated[str, Field(min_length=1, max_length=80)]], Field(max_length=100)]
DAY = 86400
SOURCE_TTL = 28 * DAY


class JobSpec(Model):
    mode: Mode
    queries: list[Text] = Field(min_length=1, max_length=25)
    topics: Topics = Field(default_factory=list)
    options: Options = Field(default_factory=Options)

    @model_validator(mode="after")
    def check(self) -> Self:
        keys = {query_key(q) for q in self.queries}
        if (
            (self.mode == "manual" and (len(self.queries) != 1 or self.topics))
            or len(keys) != len(self.queries)
            or "" in keys
        ):
            raise ValueError("Проверьте выбор фраз")
        return self


def local_ref(db, kind, external, expires):
    if not external:
        return None
    ref = db.get(kind, external) or uuid4().hex
    db.put(kind, external, ref, expires)
    return ref


def cache(db, job, group):
    now = time.time()
    expires = now + SOURCE_TTL
    for item in group["items"]:
        item["clip"] = local_ref(db, "video_ids", item["video"], expires)
        item["author"] = local_ref(db, "channel_ids", item["channel"], expires)
        db.put("clips", item["clip"], {"item": item, "until": expires}, now + DAY)
        # Обновляем только ту публикацию, которую пользователь сохранил явно.
        if item["author"] and db.get("collections", item["author"], {}).get("clip") == item["clip"]:
            db.put("shelf", item["author"], item, expires)
            db.put("collections", item["author"], db.get("collections", item["author"]), expires)
    results = db.get("results", job["id"], [])
    results.append(group)
    db.put("results", job["id"], results, job["expires"])
    job["completed"] = len(results)
    db.put("history", job["id"], job)
    db.execute(
        "DELETE FROM records WHERE kind='results' AND rowid NOT IN (SELECT rowid FROM records WHERE kind='results' ORDER BY rowid DESC LIMIT 30)"
    )


class YouTubeSearchService:
    def __init__(self, store, credentials, quota, provider: YouTubeProvider):
        self.store = store
        self.credentials = credentials
        self.quota = quota
        self.provider = provider
        self.task = None
        self.active = None
        self.cost = None
        with store.transaction() as db:
            for name, job in db.all("history").items():
                if job["status"] == "running":
                    db.put("history", name, dict(job, status="interrupted", error="interrupted"))

    def start(self, spec: JobSpec, token=None, auto_limit=45):
        if self.active:
            raise LiveError("busy")
        self.credentials.key()
        remaining = self.quota.snapshot()
        if remaining["left"][spec.mode] < len(spec.queries) or not remaining["other_left"]:
            raise LiveError("quota")
        job = {
            "id": uuid4().hex,
            "started": datetime.now(UTC).isoformat(),
            "spec": spec.model_dump(mode="json"),
            "status": "running",
            "error": None,
            "page": bool(token),
            "spent": {"search": 0, "other": 0},
            "completed": 0,
            "expires": time.time() + DAY,
        }
        with self.store.transaction() as db:
            db.put("history", job["id"], job)
            db.execute(
                "DELETE FROM records WHERE kind='history' AND rowid NOT IN (SELECT rowid FROM records WHERE kind='history' ORDER BY rowid DESC LIMIT 200)"
            )
        self.active = job
        self.cost = Cost(
            job=job["id"], cycle_limit=len(spec.queries) if spec.mode == "auto" else None
        )
        self.task = asyncio.create_task(self._run(job, spec, token, auto_limit))
        return job["id"]

    async def _run(self, job, spec, token, limit):
        status, error = "done", None
        details = PageDetails()
        try:
            for query in spec.queries:
                page = await self.provider.page(
                    query,
                    spec.options,
                    self.credentials.key(),
                    spec.mode,
                    self.cost,
                    limit,
                    token,
                    details,
                )
                self.credentials.last_check = "connected"
                with self.store.transaction() as db:
                    job["spent"] = self.cost.snapshot()
                    cache(db, job, page)
        except asyncio.CancelledError:
            status, error = "cancelled", "cancelled"
        except LiveError as exc:
            status, error = "failed", exc.code
            if error in ("invalid", "inactive", "restricted"):
                self.credentials.last_check = error
        except Exception:  # noqa: BLE001 — граница фонового задания, без вывода секретов
            # Никогда не отправляем текст исключения HTTP-клиента в журнал.
            status, error = "failed", "response"
        finally:
            self._finish(job, status, error)

    def _finish(self, job, status, error):
        job.update(status=status, error=error, spent=self.cost.snapshot())
        self.active = None
        self.task = None
        with self.store.transaction() as db:
            db.put("history", job["id"], job)

    async def stop(self):
        task, job = self.task, self.active
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            # Отмена до первого шага корутины не выполняет её finally.
            if self.active is job:
                self._finish(job, "cancelled", "cancelled")

    def results(self, name):
        groups = self.store.get("results", name)
        if groups is None:
            raise LiveError("expired")
        return [
            {"query": g["query"], "items": g["items"], "next": bool(g["token"])} for g in groups
        ]

    def more(self, name, index):
        groups = self.store.get("results", name, [])
        job = self.store.get("history", name)
        if not job or not 0 <= index < len(groups) or not groups[index]["token"]:
            raise LiveError("expired")
        group = groups[index]
        # Старые подборки могут не пройти новую проверку уникальности целиком.
        values = dict(job["spec"], queries=[group["query"]])
        if values["mode"] == "auto":
            values.update(mode="manual", topics=[])
        spec = JobSpec.model_validate(values)
        return self.start(spec, group["token"])

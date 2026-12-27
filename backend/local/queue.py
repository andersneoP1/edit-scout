"""Последовательная очередь локальных задач. Аргументы, ответы моделей и пути не журналируются."""

import asyncio
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from .ollama import InferenceCancelled, LocalError, MemoryPressure
from .settings import LocalStore, Profile

Kind = Literal["queries", "text", "image", "video"]
Status = Literal[
    "pending", "preparing", "running", "completed", "cancelled", "failed", "interrupted"
]
ONGOING = {"pending", "preparing", "running"}
MAX_JOBS = 8
HISTORY = 50


def now():
    return datetime.now(UTC).isoformat()


@dataclass
class Job:
    kind: Kind
    profile: Profile
    id: str = field(default_factory=lambda: uuid4().hex)
    created: str = field(default_factory=now)
    started: str | None = None
    ended: str | None = None
    status: Status = "pending"
    stage: str = "В очереди"
    completed: int | None = None
    total: int | None = None
    duration_ms: int | None = None
    error: str | None = None
    notices: list[str] = field(default_factory=list)
    report_id: str | None = None


class Progress:
    def __init__(self, job: Job, save):
        self.job = job
        self.save = save
        self.last = 0.0

    def step(self, stage: str, completed: int | None = None, total: int | None = None):
        if completed is not None and (not total or not 0 <= completed <= total):
            raise ValueError("Некорректные счётчики")
        if self.job.stage == stage and completed != total and time.monotonic() - self.last < 0.5:
            return
        self.job.status = "running"
        self.job.stage = stage
        self.job.completed = completed
        self.job.total = total
        self.save(self.job)
        self.last = time.monotonic()

    def notice(self, value: str):
        if value not in self.job.notices:
            self.job.notices.append(value)
            self.save(self.job)


@dataclass
class Ticket:
    job: Job
    key: str
    operation: Callable[[Progress], Awaitable[Any]]
    requires_ai: bool
    cleanup: Callable[[], None] | None
    done: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None
    stopping: bool = False
    output: Any = None


class LocalQueue:
    def __init__(self, store: LocalStore):
        self.store = store
        self.pending: deque[Ticket] = deque()
        self.active: Ticket | None = None
        self.worker: asyncio.Task | None = None
        self.results: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.closed = False
        with self.store.transaction() as db:
            for key, data in db.all("jobs").items():
                if data.get("status") in ONGOING:
                    data.update(
                        status="interrupted",
                        ended=now(),
                        error="Приложение перезапущено. Повторите задание вручную.",
                    )
                    db.put("jobs", key, data)

    def _save(self, job: Job):
        with self.store.transaction() as db:
            db.put("jobs", job.id, asdict(job))
            if job.status not in ONGOING:
                db.execute(
                    "DELETE FROM records WHERE kind='jobs' AND rowid NOT IN "
                    "(SELECT rowid FROM records WHERE kind='jobs' ORDER BY rowid DESC LIMIT ?)",
                    (HISTORY,),
                )

    def _trim(self):
        while self.results and (
            len(self.results) > 12 or next(iter(self.results.values()))[0] < time.monotonic()
        ):
            self.results.popitem(last=False)

    def result(self, key):
        self._trim()
        return self.results.get(key, (None, None))[1]

    def records(self):
        self._trim()
        with self.store.transaction() as db:
            data = list(db.all("jobs").values())
        return sorted(data, key=lambda job: job["created"], reverse=True)

    def tickets(self):
        return ([self.active] if self.active else []) + list(self.pending)

    def submit(
        self, kind: Kind, profile: Profile, key: str, operation, *, requires_ai=True, cleanup=None
    ) -> Ticket:
        if self.closed:
            raise LocalError("Сервер останавливается.")
        if any(t.key == key for t in self.tickets()):
            raise LocalError("Такое задание уже в очереди.")
        if len(self.tickets()) >= MAX_JOBS:
            raise LocalError("Очередь заполнена. Дождитесь завершения одной из задач.")
        ticket = Ticket(Job(kind, profile), key, operation, requires_ai, cleanup)
        self._save(ticket.job)
        self.pending.append(ticket)
        if not self.worker or self.worker.done():
            self.worker = asyncio.create_task(self._drain())
        return ticket

    def _finish(self, ticket: Ticket, status: Status, error=None):
        job = ticket.job
        try:
            if ticket.cleanup:
                ticket.cleanup()
        except OSError:
            job.notices.append("Не удалось очистить временные файлы. Повторим при запуске.")
        job.status = status
        job.ended = now()
        job.error = error
        if status == "completed":
            self.results[job.id] = (time.monotonic() + 900, ticket.output)
            self._trim()
        try:
            self._save(job)
        finally:
            ticket.done.set()

    async def _drain(self):
        while self.pending:
            ticket = self.active = self.pending.popleft()
            job = ticket.job
            job.status = "preparing"
            job.stage = "Подготовка"
            job.started = now()
            start = time.monotonic()
            error = None
            status: Status = "completed"
            try:
                self._save(job)
                ticket.task = asyncio.create_task(ticket.operation(Progress(job, self._save)))
                ticket.output = await ticket.task
            except (asyncio.CancelledError, InferenceCancelled):
                status = "interrupted" if self.closed else "cancelled"
                error = "Сервер остановлен." if self.closed else "Запрос отменён."
            except (MemoryPressure, MemoryError):
                status, error = (
                    "failed",
                    "Недостаточно памяти. Освободите ресурсы или переключите профиль.",
                )
            except LocalError as exc:
                status, error = "failed", str(exc)
            except Exception:  # noqa: BLE001 — граница обработки локальных задач
                # Не раскрываем stderr, содержимое файла и детали локального окружения.
                status, error = "failed", "Не удалось завершить локальную обработку."
            finally:
                job.duration_ms = round(1000 * (time.monotonic() - start))
                self.active = None
                self._finish(ticket, status, error)

    async def cancel(self, key: str):
        ticket = next((t for t in self.tickets() if t.job.id == key), None)
        if not ticket:
            return False
        if ticket is self.active:
            if ticket.task and not ticket.stopping:
                ticket.stopping = True
                ticket.task.cancel()
            await ticket.done.wait()
        else:
            self.pending.remove(ticket)
            self._finish(
                ticket,
                "interrupted" if self.closed else "cancelled",
                "Сервер остановлен." if self.closed else "Запрос отменён.",
            )
        return True

    async def wait(self, ticket: Ticket):
        try:
            await ticket.done.wait()
        except asyncio.CancelledError:
            await self.cancel(ticket.job.id)
            raise InferenceCancelled("Запрос отменён.") from None
        if ticket.job.status == "completed":
            return ticket.output
        if ticket.job.status in ("cancelled", "interrupted"):
            raise InferenceCancelled("Запрос отменён.")
        raise LocalError(ticket.job.error or "Локальная обработка не выполнена.")

    async def stop(self, *, ai_only=False):
        # Сначала снимаем ожидающие задания, чтобы при остановке не стартовало следующее.
        for ticket in reversed(self.tickets()):
            if not ai_only or ticket.requires_ai:
                await self.cancel(ticket.job.id)

    async def close(self):
        self.closed = True
        await self.stop()
        if self.worker:
            await self.worker
        self.results.clear()

"""Ограниченный локальный замер очереди с синтетическими запросами к установленной Qwen."""

import asyncio
import tempfile
import time
from pathlib import Path

import psutil

from backend.local.ollama import LocalError, OllamaProvider
from backend.local.queries import QueryRequest
from backend.local.resources import MIB, PROFILES, nvidia
from backend.local.service import InferenceService
from backend.local.settings import AISettings, LocalStore


async def measure(service, ticket):
    readings = []
    while not ticket.done.is_set():
        reading = await asyncio.to_thread(nvidia)
        if reading:
            readings.append(reading)
            if (reading["temperature"] or 0) >= 80 or (
                reading["free_mib"] is not None and reading["free_mib"] < 140
            ):
                await service.queue.cancel(ticket.job.id)
                raise LocalError("Тест остановлен из-за температуры или нехватки видеопамяти.")
        await asyncio.wait([service.queue.worker], timeout=0.45)
    answer = await service.queue.wait(ticket)
    maxima = [
        max((r[field] for r in readings if r[field] is not None), default=None)
        for field in ("used_mib", "temperature", "percent")
    ]
    print(
        ticket.job.profile,
        ticket.job.kind,
        ticket.job.duration_ms,
        "ms, GPU MiB/C/%",
        maxima,
        "RSS MiB",
        round(psutil.Process().memory_info().rss / MIB, 1),
        ticket.job.notices,
        answer.output.model_dump() if ticket.job.kind == "image" else "",
        flush=True,
    )


async def run(service):
    for profile, limits in PROFILES.items():
        service.store.configure(AISettings(enabled=True, profile=profile, context=limits.context))
        for kind in ("text", "image"):
            await measure(service, service.submit(kind))
        status = await service.provider.inspect(service.store.settings().model)
        print("active context", status["selected"].active_context, flush=True)
    service.store.configure(AISettings(enabled=True))
    spec = QueryRequest(
        topic="Бизнес", description="Владелец пекарни рассказывает о закупках", count=5
    )
    task = service.submit("queries", spec)
    while task.job.status in ("pending", "preparing"):
        await asyncio.sleep(0.03)
    await asyncio.sleep(0.8)
    start = time.perf_counter()
    cancelled = await service.queue.cancel(task.job.id)
    print(
        "cancel",
        cancelled,
        task.job.status,
        round(1000 * (time.perf_counter() - start)),
        "ms",
        flush=True,
    )
    if task.job.status != "cancelled":
        raise LocalError("Не подтверждена отмена.")
    await measure(service, service.submit("queries", spec))


async def main():
    root = Path(".runtime/tests")
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=root) as directory:
        service = InferenceService(OllamaProvider(), LocalStore(Path(directory) / "queue.db"))
        try:
            async with asyncio.timeout(240):
                await run(service)
        except LocalError as exc:
            raise SystemExit(str(exc)) from None
        finally:
            await service.close()


if __name__ == "__main__":
    from scripts import utf8_console

    utf8_console()
    asyncio.run(main())

import hashlib
from typing import Literal

from .diagnostics import diagnose
from .ollama import LLMProvider, LocalError, MemoryPressure
from .queries import QueryRequest, generate_queries
from .queue import LocalQueue, Progress
from .resources import ResourceMonitor, bounded
from .settings import AISettings, LocalStore

ModelTask = Literal["text", "image", "queries"]


class InferenceService:
    def __init__(self, provider: LLMProvider, store: LocalStore, *, with_gpu=True):
        self.provider = provider
        self.store = store
        self.monitor = ResourceMonitor(with_gpu)
        self.queue = LocalQueue(store)

    def submit(self, kind: ModelTask, spec: QueryRequest | None = None):
        settings = bounded(self.store.settings())
        if not settings.enabled:
            raise LocalError("Включите локальный ИИ в настройках.")
        if (kind == "queries") != (spec is not None):
            raise LocalError("Проверьте параметры задания.")
        key = (
            kind
            + ":"
            + hashlib.sha256((spec.model_dump_json() if spec else "").encode()).hexdigest()
        )

        async def operation(progress: Progress):
            return await self._execute(progress, settings, kind, spec)

        return self.queue.submit(kind, settings.profile, key, operation)

    async def _execute(
        self, progress: Progress, settings: AISettings, kind: ModelTask, spec: QueryRequest | None
    ):
        reading = await self.monitor.read()
        free = (reading["gpu"] or {}).get("free_mib")
        if free is not None and free < 450 and settings.context > 2048:
            settings = settings.model_copy(update={"context": 2048, "profile": "eco"})
            progress.notice("Свободно менее 450 МиБ VRAM. Уменьшены контекст и размер пакета.")
        for attempt in range(2):
            try:
                if spec is not None:
                    return await generate_queries(self.provider, settings, spec, progress=progress)
                progress.step(
                    "Анализ изображения" if kind == "image" else "Проверка текстового ответа"
                )
                return await diagnose(self.provider, settings, kind)
            except MemoryPressure:
                if attempt or settings.profile == "eco":
                    raise
                settings = settings.model_copy(update={"context": 2048, "profile": "eco"})
                progress.notice("Мало памяти. Повтор в экономичном режиме с контекстом 2048.")
        raise LocalError("Локальная обработка остановлена.")

    async def run(self, operation, *args):
        # Сохраняем синхронный контракт старых клиентов. Планировщик ждёт своей очереди.
        if operation is generate_queries:
            ticket = self.submit("queries", args[0])
        else:
            if self.queue.tickets():
                raise LocalError("Локальная модель занята. Завершите текущий запрос.")
            ticket = self.submit(args[0])
        return await self.queue.wait(ticket)

    async def stop(self):
        await self.queue.stop(ai_only=True)

    async def close(self):
        await self.queue.close()
        await self.provider.close()
        self.store.close()

"""Оркестрация стадий. Сбой одной модальности не стирает результаты другой."""

import asyncio
import time
from contextlib import contextmanager, nullcontext

from pydantic import Field

from ..domain import Model
from ..local.ollama import InferenceCancelled, LocalError
from ..local.queue import Progress, now
from ..local.resources import PROFILES, bounded
from ..local.service import InferenceService
from ..local.settings import AISettings
from .assessment import assess
from .audio import measure
from .library import ALGORITHM, Library, Report, Summary, Versions, same_run
from .options import AnalysisOptions, Span
from .rating import Weights
from .scenes import scan
from .speech import speech_id, transcribe
from .tools import version
from .uploads import Upload, Uploads
from .vision import inspect_frames


class Start(Model):
    options: AnalysisOptions
    repeat: bool = Field(False, strict=True)


def elapsed(start):
    return round(1000 * (time.monotonic() - start))


class Stages:
    def __init__(self, progress: Progress):
        self.progress = progress
        self.timings: dict[str, int] = {}
        self.partial = False

    def warn(self, message):
        self.partial = True
        self.progress.notice(message)

    @contextmanager
    def step(self, code, name):
        start = time.monotonic()
        self.progress.step(name)
        try:
            yield
        except InferenceCancelled:
            raise
        except LocalError as exc:
            self.warn(str(exc))
        except (OSError, ImportError, ValueError, RuntimeError, MemoryError, OverflowError):
            self.warn(
                f"Этап «{name}» выполнен не полностью. Проверьте локальные инструменты и ресурсы."
            )
        finally:
            self.timings[code] = elapsed(start)


class AnalysisService:
    def __init__(self, local: InferenceService, uploads: Uploads):
        self.local = local
        self.uploads = uploads
        self.library = Library(local.store)

    def settings(self, options):
        settings = self.local.store.settings()
        if options.depth != "technical" and not settings.enabled:
            raise LocalError(
                "Локальный ИИ выключен. Включите его в настройках или выберите технический анализ."
            )
        return bounded(settings.model_copy(update={"profile": options.profile}))

    async def identify(self, item: Upload, options: AnalysisOptions, settings: AISettings):
        models = Versions(opencv=version("opencv-python-headless"))
        if options.depth != "technical" and item.info.audio:
            try:
                models.speech_id = await asyncio.to_thread(
                    speech_id, PROFILES[options.profile].speech_model
                )
            except OSError:
                pass
        if options.depth == "full":
            models.vision_model = settings.model
            models.context = settings.context
            try:
                status = await self.local.provider.inspect(settings.model)
                model = status["selected"]
                models.ollama = status["version"]
                if model and "vision" in model.capabilities and "completion" in model.capabilities:
                    models.vision_digest = model.digest
                    models.context = min(settings.context, model.max_context or settings.context)
            except InferenceCancelled:
                raise
            except LocalError:
                pass
        return models

    async def submit(self, token: str, start: Start):
        item = self.uploads.get(token)
        options = start.options
        clip = options.clip(item.info.duration)
        settings = self.settings(options)
        item.reserved = True
        queued = False
        try:
            models = await self.identify(item, options, settings)
            if not start.repeat:
                previous = await asyncio.to_thread(self.library.list, item.digest)
                match = next(
                    (s for s in previous if same_run(s, item.digest, options, clip, models)), None
                )
                if match:
                    return {"duplicate": match, "job": None}
            if self.settings(options) != settings:
                raise LocalError("Настройки изменились. Проверьте параметры и повторите запуск.")

            async def operation(progress: Progress):
                return await self.run(item, options, clip, settings, models, progress)

            ticket = self.local.queue.submit(
                "video",
                options.profile,
                "video:" + item.digest,
                operation,
                requires_ai=options.depth != "technical",
                cleanup=lambda: self.uploads.remove(item),
            )
            queued = True
            return {"duplicate": None, "job": ticket.job}
        finally:
            if not queued:
                item.reserved = False

    async def audio_stage(self, item, options, clip, models, stages):
        audio = transcript = None
        if not item.info.audio:
            stages.progress.notice("У файла нет звуковой дорожки. Звук и речь не оценивались.")
            return audio, transcript
        want = options.depth != "technical"
        limits = PROFILES[options.profile]
        if want and not models.speech_id:
            stages.warn(
                f"Нет доступной модели речи {limits.speech_model}. Проверьте установку -Media."
            )
        scratch = self.uploads.waveform(clip.length) if want and models.speech_id else nullcontext()
        try:
            with scratch as pcm:
                if want and models.speech_id and pcm is None:
                    stages.warn(
                        "Мало места для временной дорожки. Выполнены только измерения звука."
                    )
                with stages.step("audio", "Громкость и тишина"):
                    audio = await measure(item.path, item.info, clip, pcm, stages.progress)
                    if audio.limited or audio.duration < clip.length - 0.25:
                        stages.warn(
                            "Измерения звука покрывают только часть отрезка или достигнут предел отметок."
                        )
                if pcm and audio and not audio.silent:
                    with stages.step("speech", "Подготовка распознавания"):
                        if models.speech_id != await asyncio.to_thread(
                            speech_id, limits.speech_model
                        ):
                            raise LocalError(
                                "Модель речи изменилась. Повторите анализ для новой версии."
                            )
                        gpu = (await self.local.monitor.read())["gpu"]
                        transcript = await transcribe(pcm, clip, limits, gpu, stages.progress)
                        if transcript.partial:
                            stages.warn(
                                "Часть слов или сегментов не удалось подтвердить. Проверьте метки по оригиналу."
                            )
                        if not transcript.segments:
                            stages.progress.notice("Речь на отрезке не распознана.")
                elif audio and audio.silent:
                    stages.progress.notice("В выбранном интервале нет сигнала.")
        except OSError:
            stages.warn(
                "Ошибка работы с временной звуковой дорожкой. Проверьте права и свободное место."
            )
        return audio, transcript

    async def run(
        self,
        item: Upload,
        options: AnalysisOptions,
        clip: Span,
        settings: AISettings,
        models: Versions,
        progress: Progress,
    ):
        begin = time.monotonic()
        stages = Stages(progress)
        progress.step("Проверка ресурсов")
        gpu = (await self.local.monitor.read()).get("gpu") or {}
        scenes = vision = None
        with stages.step("scenes", "Изменения кадра"):
            scenes = await scan(
                item.path, item.info, clip, PROFILES[options.profile], gpu.get("free_mib"), progress
            )
            if scenes.method == "FFmpeg":
                stages.warn(
                    "OpenCV недоступен. Использовано упрощённое сравнение без оценки масштаба."
                )
        audio, transcript = await self.audio_stage(item, options, clip, models, stages)
        if options.depth == "full" and scenes:
            with stages.step("vision", "Подготовка изображений"):
                if not models.vision_digest:
                    raise LocalError(
                        "Не удалось подтвердить локальную модель с поддержкой изображений. Проверьте Ollama."
                    )
                current = (await self.local.provider.inspect(settings.model))["selected"]
                if not current or current.digest != models.vision_digest:
                    raise LocalError("Версия модели изображения изменилась. Повторите анализ.")
                vision = await inspect_frames(
                    item.path,
                    item.info,
                    scenes.frames,
                    settings,
                    self.local.provider,
                    self.local.monitor,
                    progress,
                )
                if len(vision.frames) < vision.planned:
                    stages.warn(
                        f"Получены наблюдения по {len(vision.frames)} из {vision.planned} выбранных кадров."
                    )
        progress.step("Подготовка отчёта")
        start = time.monotonic()
        weights = Weights()
        assessment = await asyncio.to_thread(
            assess, options, clip, item.info, scenes, audio, transcript, vision, weights
        )
        stages.timings["report"] = elapsed(start)
        rating = assessment.rating
        header = Summary(
            id=progress.job.id,
            filename=item.name,
            digest=item.digest,
            created=now(),
            algorithm=ALGORITHM,
            options=options,
            clip=clip,
            models=models,
            duration_ms=elapsed(begin),
            status="partial" if stages.partial else "completed",
            overall=rating.overall,
            coverage=rating.coverage,
            confidence=rating.confidence,
            weights=weights,
        )
        report = Report(
            summary=header,
            info=item.info,
            timings=stages.timings,
            notices=progress.job.notices.copy(),
            scenes=scenes,
            audio=audio,
            transcript=transcript,
            vision=vision,
            assessment=assessment,
        )
        progress.step("Сохранение отчёта")
        save = asyncio.create_task(asyncio.to_thread(self.library.save, report))
        try:
            await asyncio.shield(save)
        except asyncio.CancelledError:
            await save
            await asyncio.to_thread(self.library.delete, header.id, header.revision)
            raise
        progress.job.report_id = header.id
        return {"report_id": header.id}

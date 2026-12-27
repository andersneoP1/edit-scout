"""Индекс и содержимое локальных отчётов. Список не загружает расшифровки."""

from typing import Annotated, Literal

from pydantic import Field, ValidationError, computed_field

from ..domain import Model
from ..local.ollama import LocalError
from ..local.queue import now
from ..local.settings import LocalStore
from .assessment import Assessment
from .audio import Audio
from .options import AnalysisOptions, Span
from .probe import MediaInfo
from .rating import Weights, aggregate
from .scenes import Scenes
from .speech import Transcript
from .subtitles import available
from .vision import Vision

ALGORITHM = "local-0.4.0-1"
RecordId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
Note = Annotated[str, Field(max_length=10000)]
Revision = Annotated[int, Field(ge=1, strict=True)]


class Versions(Model):
    speech_id: str | None = None
    vision_model: str | None = None
    vision_digest: str | None = None
    ollama: str | None = None
    context: int | None = None
    opencv: str | None = None


class Summary(Model):
    id: RecordId
    filename: str
    digest: str
    created: str
    algorithm: str
    options: AnalysisOptions
    clip: Span
    models: Versions
    duration_ms: int
    status: Literal["completed", "partial"]
    overall: int | None
    coverage: int
    confidence: int | None
    revision: Revision = 1
    note: Note = ""
    weights: Weights


class ReportBody(Model):
    info: MediaInfo
    timings: dict[str, int]
    notices: list[str]
    scenes: Scenes | None
    audio: Audio | None
    transcript: Transcript | None
    vision: Vision | None
    assessment: Assessment


class Report(ReportBody):
    summary: Summary

    @computed_field
    @property
    def formats(self) -> list[str]:
        return available(self.transcript, self.summary.clip)


class ReportChange(Model):
    revision: Revision
    note: Note | None = None
    weights: Weights | None = None


def same_run(summary: Summary, digest: str, options: AnalysisOptions, clip: Span, models: Versions):
    return (
        summary.digest == digest
        and summary.algorithm == ALGORITHM
        and summary.options.model_copy(update={"end": clip.end})
        == options.model_copy(update={"end": clip.end})
        and summary.clip == clip
        and summary.models == models
    )


def ensure_revision(value, expected):
    if value.revision != expected:
        raise LocalError(
            "Запись изменилась в другой вкладке. Откройте её заново перед сохранением."
        )


class Library:
    def __init__(self, store: LocalStore):
        self.store = store

    def list(self, digest=None):
        with self.store.transaction() as db:
            items = db.all("media_index")
        try:
            return sorted(
                (
                    Summary.model_validate(s)
                    for s in items.values()
                    if not digest or s.get("digest") == digest
                ),
                key=lambda s: s.created,
                reverse=True,
            )
        except (ValidationError, AttributeError):
            raise LocalError(
                "Не удалось прочитать индекс отчётов. Сохраните резервную копию базы."
            ) from None

    def save(self, report: Report):
        # Сериализуем объёмный ответ до начала транзакции.
        body = report.model_dump_json(exclude={"summary", "formats"})
        key = report.summary.id
        with self.store.transaction() as db:
            db.execute(
                "INSERT INTO records(kind,name,value) VALUES('media_report',?,?)", (key, body)
            )
            db.put("media_index", key, report.summary.model_dump(mode="json"))

    @staticmethod
    def _header(db, key):
        data = db.get("media_index", key)
        if data is None:
            raise LocalError("Отчёт не найден. Обновите историю.")
        try:
            return Summary.model_validate(data)
        except ValidationError:
            raise LocalError("Не удалось прочитать параметры отчёта.") from None

    def read(self, key):
        with self.store.transaction() as db:
            summary = self._header(db, key)
            raw = db.execute(
                "SELECT value FROM records WHERE kind='media_report' AND name=?", (key,)
            ).scalar()
        try:
            body = ReportBody.model_validate_json(raw)
            report = Report.model_construct(summary=summary, **vars(body))
            if body.assessment.rating.weights != summary.weights:
                report.assessment.rating = aggregate(
                    body.assessment.rating.criteria, summary.weights
                )
            return report
        except (TypeError, ValueError):
            raise LocalError("Отчёт повреждён или требует другой версии приложения.") from None

    def update(self, key, change: ReportChange):
        if change.note is None and change.weights is None:
            raise LocalError("Укажите заметку или веса.")
        report = self.read(key)
        header = report.summary
        ensure_revision(header, change.revision)
        if change.weights is not None:
            header.weights = change.weights
            rating = report.assessment.rating = aggregate(
                report.assessment.rating.criteria, change.weights
            )
            header.overall, header.coverage, header.confidence = (
                rating.overall,
                rating.coverage,
                rating.confidence,
            )
        if change.note is not None:
            header.note = change.note
        header.revision += 1
        with self.store.transaction() as db:
            ensure_revision(self._header(db, key), change.revision)
            db.put("media_index", key, header.model_dump(mode="json"))
        return report

    def delete(self, key, revision):
        with self.store.transaction() as db:
            ensure_revision(self._header(db, key), revision)
            db.delete("media_report", key)
            db.delete("media_index", key)
            for group_id, group in db.all("media_groups").items():
                if key in group["report_ids"]:
                    group["report_ids"].remove(key)
                    group["revision"] += 1
                    group["updated"] = now()
                    db.put("media_groups", group_id, group)
            job = db.get("jobs", key)
            if job and job.get("report_id") == key:
                job["report_id"] = None
                db.put("jobs", key, job)

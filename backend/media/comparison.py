"""Ручные подборки локальных материалов. Никакой привязки к автору или Live."""

from collections import Counter, defaultdict
from typing import Annotated, Self
from uuid import uuid4

from pydantic import Field, model_validator

from ..domain import Model
from ..local.ollama import LocalError
from ..local.queue import now
from .library import Library, Note, RecordId, Report, Revision, Summary, ensure_revision
from .rating import TITLES

Title = Annotated[str, Field(min_length=1, max_length=100)]


class Selection(Model):
    report_ids: list[RecordId] = Field(min_length=2, max_length=12)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(set(self.report_ids)) != len(self.report_ids):
            raise ValueError("Повтор отчёта")
        return self


class Create(Selection):
    name: Title
    note: Note = ""


class Edit(Create):
    revision: Revision


class Collection(Model):
    id: RecordId
    name: Title
    note: Note
    report_ids: list[RecordId]
    revision: Revision
    updated: str


class Row(Model):
    summary: Summary
    counted: bool
    lufs: float | None
    rms_db: float | None
    peak_db: float | None
    jumps: int | None
    layout: str | None
    graphics: str | None
    frames: int
    scores: dict[str, int | None]


class Repeat(Model):
    name: str
    source: str
    references: dict[str, float | None]
    recommendation: str | None = None


class Comparison(Model):
    rows: list[Row]
    unique_files: int
    scored: int
    coverage: int | None
    loudness_range: float | None
    style: str
    strengths: list[Repeat]
    issues: list[Repeat]
    warnings: list[str]


def common(values):
    observed = [v for v in values if "неясно" not in v]
    if len(observed) < 2:
        return None
    label, count = Counter(observed).most_common(1)[0]
    return label if count > len(observed) / 2 else "Разные варианты"


def row(report: Report, counted: bool):
    frames = report.vision.frames if report.vision else []
    a = report.audio
    return Row(
        summary=report.summary,
        counted=counted,
        lufs=a.lufs if a else None,
        rms_db=a.rms_db if a else None,
        peak_db=a.peak_db if a else None,
        jumps=len(a.jumps) if a else None,
        frames=len(frames),
        layout=common([f.value("layout") + " · " + f.value("focus") for f in frames]),
        graphics=common([f.value("graphics") for f in frames]),
        scores={c.code: c.score for c in report.assessment.rating.criteria},
    )


def collect(report, strengths, issues, actions):
    key = report.summary.id
    for c in report.assessment.rating.criteria:
        if c.code in report.assessment.rating.strengths:
            strengths[c.code][key] = c.times[0] if c.times else None
        if c.code in report.assessment.rating.weaknesses:
            name = (c.name, "Эвристика критерия")
            issues[name][key] = c.times[0] if c.times else None
            actions.setdefault(name, c.recommendation)
    for e in report.assessment.events:
        if not e.action or e.category not in ("issue", "pause"):
            continue
        if e.category == "pause" and e.certainty == "low":
            continue
        if e.code in ("clip", "jump", "hold"):
            source = "Техническое измерение"
        elif e.code in ("repeat", "restart", "idea_repeat", "intro", "speech_pause", "filler"):
            source = "Расшифровка · гипотеза"
        else:
            source = "Выборка кадров · гипотеза"
        name = (e.title, source)
        issues[name].setdefault(key, e.start)
        actions.setdefault(name, e.action)


def compare(library: Library, spec: Selection):
    seen = set()
    rows = []
    strengths = defaultdict(dict)
    issues = defaultdict(dict)
    actions = {}
    for key in spec.report_ids:
        report = library.read(key)
        digest = report.summary.digest
        rows.append(row(report, digest not in seen))
        if digest not in seen:
            seen.add(digest)
            collect(report, strengths, issues, actions)
    selected = [r for r in rows if r.counted]
    levels = [r.lufs for r in selected if r.lufs is not None]
    layouts = [r.layout for r in selected if r.layout and r.layout != "Разные варианты"]
    style = "Для сопоставления оформления нужны два разных видео с повторяющимся оформлением внутри каждого."
    if len(layouts) >= 2:
        label, n = Counter(layouts).most_common(1)[0]
        style = (
            f"По выборке {n} из {len(layouts)} сопоставимых видео объединяет оформление «{label}»."
            if n >= 2
            else "На сопоставимых выборках доминирующие композиции и акценты различаются."
        )
    warnings = [
        "Сравнение описывает только эти отрезки. Для вывода о постоянном качестве автора данных недостаточно."
    ]
    if len(seen) < len(rows):
        warnings.append("Одинаковое содержимое учитывается один раз по первому выбранному отчёту.")
    if len({r.summary.weights.model_dump_json() for r in selected}) > 1:
        warnings.append(
            "Веса различаются. Перед сравнением общих оценок установите одинаковые веса."
        )
    if (
        len(
            {
                (
                    r.summary.algorithm,
                    r.summary.models.model_dump_json(),
                    r.summary.options.profile,
                    r.summary.options.depth,
                )
                for r in selected
            }
        )
        > 1
    ):
        warnings.append(
            "Наблюдения получены с разными моделями, глубиной, алгоритмом или профилем."
        )
    if any(r.summary.status == "partial" for r in selected):
        warnings.append(
            "В подборке есть частичные отчёты. Неизвестные значения не участвуют в сопоставлении."
        )
    return Comparison(
        rows=rows,
        unique_files=len(seen),
        scored=sum(r.summary.overall is not None for r in selected),
        coverage=round(sum(r.summary.coverage for r in selected) / len(selected))
        if selected
        else None,
        loudness_range=round(max(levels) - min(levels), 2) if len(levels) >= 2 else None,
        style=style,
        warnings=warnings,
        strengths=[
            Repeat(name=TITLES[k][0], source="Эвристика критерия", references=refs)
            for k, refs in strengths.items()
            if len(refs) >= 2
        ],
        issues=[
            Repeat(
                name=name, source=source, references=refs, recommendation=actions[(name, source)]
            )
            for (name, source), refs in sorted(issues.items(), key=lambda pair: -len(pair[1]))
            if len(refs) >= 2
        ],
    )


class Collections:
    def __init__(self, library: Library):
        self.library = library

    def list(self):
        with self.library.store.transaction() as db:
            return [Collection.model_validate(s) for s in db.all("media_groups").values()]

    @staticmethod
    def current(db, key, revision):
        data = db.get("media_groups", key)
        if not data:
            raise LocalError("Подборка уже удалена.")
        ensure_revision(Collection.model_validate(data), revision)

    def save(self, body: Create | Edit, key=None):
        with self.library.store.transaction() as db:
            if key:
                self.current(db, key, body.revision)
            for report_id in body.report_ids:
                self.library._header(db, report_id)
            item = Collection(
                id=key or uuid4().hex,
                updated=now(),
                revision=body.revision + 1 if key else 1,
                name=body.name,
                note=body.note,
                report_ids=body.report_ids,
            )
            db.put("media_groups", item.id, item.model_dump(mode="json"))
        return item

    def delete(self, key, revision):
        with self.library.store.transaction() as db:
            self.current(db, key, revision)
            db.delete("media_groups", key)

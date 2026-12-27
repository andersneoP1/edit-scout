"""Редакторская эвристика только для разрешённых локальных материалов."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ..domain import Model, Percent

Weight = Annotated[int, Field(ge=0, le=100, strict=True)]
Area = Literal["picture", "audio", "speech", "vision"]


class Weights(Model):
    pace: Weight = 9
    pauses: Weight = 9
    transitions: Weight = 8
    captions: Weight = 5
    readability: Weight = 7
    inserts: Weight = 5
    zoom: Weight = 3
    motion: Weight = 4
    sound: Weight = 14
    color: Weight = 7
    composition: Weight = 8
    opening: Weight = 8
    consistency: Weight = 5
    structure: Weight = 8

    @model_validator(mode="after")
    def positive(self) -> Self:
        if not any(self.model_dump().values()):
            raise ValueError("Хотя бы один вес должен быть больше нуля.")
        return self


TITLES = {
    "pace": ("Динамика", "picture"),
    "pauses": ("Работа с паузами", "speech"),
    "transitions": ("Точность монтажных переходов", "picture"),
    "captions": ("Оформление субтитров", "vision"),
    "readability": ("Читаемость текста", "vision"),
    "inserts": ("Уместность видеовставок", "vision"),
    "zoom": ("Уместность зумирования", "picture"),
    "motion": ("Моушн-графика", "vision"),
    "sound": ("Работа со звуком", "audio"),
    "color": ("Цвет и экспозиция", "vision"),
    "composition": ("Композиция кадра", "vision"),
    "opening": ("Начало ролика", "speech"),
    "consistency": ("Визуальная последовательность", "vision"),
    "structure": ("Смысловая структура", "speech"),
}


class Criterion(Model):
    code: str
    name: str
    area: Area
    applicable: bool | None
    score: Percent | None
    source: str
    observation: str
    coverage: Percent
    confidence: Percent
    explanation: str
    recommendation: str | None
    times: list[float]


class Rating(Model):
    weights: Weights
    criteria: list[Criterion]
    overall: Percent | None
    coverage: Percent
    confidence: Percent | None
    counted: int
    explanation: str
    strengths: list[str]
    weaknesses: list[str]


def percent(n):
    return max(0, min(100, round(n)))


def criterion(
    code,
    source,
    observation,
    explanation,
    *,
    score=None,
    coverage=0,
    confidence=0,
    action=None,
    times=(),
    excluded=False,
):
    name, area = TITLES[code]
    return Criterion(
        code=code,
        name=name,
        area=area,
        applicable=False if excluded else True if score is not None else None,
        score=percent(score) if score is not None else None,
        confidence=percent(confidence),
        coverage=percent(coverage),
        source=source,
        observation=observation,
        explanation=explanation,
        recommendation=action,
        times=sorted(set(times))[:16],
    )


def aggregate(criteria: list[Criterion], weights: Weights) -> Rating:
    by_code = {row.code: row for row in criteria}
    if by_code.keys() != TITLES.keys() or len(criteria) != len(TITLES):
        raise ValueError("Требуется один результат по каждому критерию.")
    rows = [by_code[key] for key in TITLES]
    configured = weights.model_dump()
    eligible = [c for c in rows if c.applicable is not False and configured[c.code]]
    used = [
        c for c in eligible if c.applicable and c.score is not None and c.coverage and c.confidence
    ]
    denominator = sum(configured[c.code] for c in eligible)
    observed = sum(configured[c.code] * c.coverage for c in used)
    mass = [configured[c.code] * c.coverage * c.confidence for c in used]
    total = sum(mass)
    effective = total**2 / sum(m * m for m in mass) if total else 0
    coverage = observed / denominator if denominator else 0
    confidence = total / observed if observed else None
    overall = None
    if len(used) < 4 or len({row.area for row in used}) < 2:
        why = "Для общего балла нужны хотя бы четыре критерия из двух групп наблюдений."
    elif coverage < 30 or (confidence or 0) < 38:
        why = "Для общего балла нужно покрытие от 30% и уверенность от 38%."
    elif effective < 3:
        why = "Вес сосредоточен на слишком малом числе признаков. Проверьте настройки весов."
    else:
        overall = percent(sum(c.score * m for c, m in zip(used, mass, strict=True)) / total)
        why = "Вклад зависит от заданного веса, покрытия и уверенности. Это предварительный ориентир для редактора."
    reliable = sorted(
        (c for c in used if c.confidence >= 45 and c.coverage >= 40), key=lambda c: c.score
    )
    return Rating(
        weights=weights,
        criteria=rows,
        overall=overall,
        coverage=percent(coverage),
        confidence=percent(confidence) if confidence is not None else None,
        counted=len(used),
        explanation=why,
        strengths=[c.code for c in reversed(reliable) if c.score >= 75][:4],
        weaknesses=[c.code for c in reliable if c.score < 65 and c.recommendation][:4],
    )

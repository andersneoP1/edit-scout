"""Наблюдения для отчёта, навигации и экспорта."""

from typing import Literal

from ..domain import Model

Category = Literal["pause", "change", "issue", "idea"]
Certainty = Literal["low", "medium", "high"]


class Event(Model):
    code: str
    category: Category
    start: float
    end: float | None = None
    title: str
    observation: str
    source: str
    certainty: Certainty
    action: str | None = None

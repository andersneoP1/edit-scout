"""Параметры анализа. Временные отметки всегда относятся к началу исходного файла."""

import math
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ..domain import Model
from ..local.ollama import LocalError
from ..local.settings import Profile

Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]
Depth = Literal["technical", "speech", "full"]


class Span(Model):
    start: Seconds
    end: Seconds

    @model_validator(mode="after")
    def order(self) -> Self:
        if self.end <= self.start:
            raise ValueError("Конец отрезка должен быть позже начала.")
        return self

    @property
    def length(self):
        return self.end - self.start


class AnalysisOptions(Model):
    profile: Profile = "balanced"
    depth: Depth = "speech"
    start: Seconds = 0
    end: Seconds | None = None
    short_min: int = Field(20, ge=5, le=180, strict=True)
    short_max: int = Field(90, ge=5, le=180, strict=True)

    @model_validator(mode="after")
    def order(self) -> Self:
        if self.end is not None and self.end <= self.start or self.short_min > self.short_max:
            raise ValueError("Проверьте диапазон времени.")
        return self

    def clip(self, duration: float):
        end = self.end if self.end is not None else duration
        if not math.isfinite(duration) or end > duration + 0.0005 or self.start >= duration:
            raise LocalError("Выбранный отрезок выходит за границы видео.")
        if end - self.start < min(0.1, duration):
            raise LocalError("Выберите отрезок продолжительностью хотя бы 0,1 секунды.")
        return Span(start=self.start, end=min(duration, end))

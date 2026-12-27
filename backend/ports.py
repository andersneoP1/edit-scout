"""Small contracts between data sources, business logic and storage."""

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from .domain import Analysis, Candidate, Creator, Filters, Match, State, Weights


class SocialProvider(Protocol):
    def creators(self, today: date) -> Sequence[Creator]: ...


class ContentAnalyzer(Protocol):
    def analyze(self, creator: Creator) -> Analysis: ...


class ScoringService(Protocol):
    def score(self, creator: Creator, analysis: Analysis, weights: Weights) -> Match: ...


class SearchService(Protocol):
    def find(self, candidates: Sequence[Candidate], filters: Filters, today: date) -> list[str]: ...


class CandidateRepository(Protocol):
    def all(self) -> list[tuple[Creator, State]]: ...
    def save(self, updates: dict[str, State]) -> None: ...

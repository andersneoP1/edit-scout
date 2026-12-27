import csv
from itertools import zip_longest
from pathlib import Path
from typing import Protocol

from pydantic import Field

from ..domain import Model


class Phrase(Model):
    id: str = Field(min_length=1)
    topic: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=200)
    intent: str = Field(min_length=1)
    active: bool


class QuerySource(Protocol):
    topics: list[str]

    def ordered(self, topics: list[str] | None = None) -> list[Phrase]: ...


QUERIES = Path(__file__).with_name("queries.tsv")


class QueryLibrary:
    def __init__(self, path: Path = QUERIES):
        groups = {}
        seen = set()
        phrases = set()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                value = Phrase.model_validate(row)
                if value.id in seen or value.text.casefold() in phrases:
                    raise ValueError("Повтор идентификатора или фразы")
                seen.add(value.id)
                phrases.add(value.text.casefold())
                if value.active:
                    groups.setdefault(value.topic, []).append(value)
        # Сначала по одной фразе из каждой темы, затем вторые и т. д.
        self.topics = list(groups)
        self.phrases = [p for group in zip_longest(*groups.values()) for p in group if p]

    def ordered(self, topics=None):
        return [p for p in self.phrases if topics is None or p.topic in topics]

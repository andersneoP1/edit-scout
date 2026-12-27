from collections import Counter
from datetime import date

import pytest
from pydantic import ValidationError

from backend.domain import Weights
from backend.fixtures.provider import DemoProvider
from backend.scoring import DemoAnalyzer, DemoScoring, priority

people = DemoProvider().creators(date(2026, 1, 1))
analyzer = DemoAnalyzer()
scorer = DemoScoring()


def test_seed_and_distribution():
    assert people == DemoProvider().creators(date(2026, 1, 1))
    assert Counter(p.platform for p in people) == {"Instagram": 90, "YouTube": 60}
    for key in ["id", "name", "username", "avatar"]:
        assert len({getattr(p, key) for p in people}) == 150
    assert all(
        len(p.posts) >= 3
        and len(p.metrics) == 14
        and (not p.contact or p.contact.endswith("@example.com"))
        for p in people
    )
    scores = [scorer.score(p, analyzer.analyze(p), Weights()).score for p in people]
    assert min(scores) < 50 and max(scores) >= 85
    assert len(set(map(priority, scores))) == 4


def test_potential_and_missing_evidence():
    p = people[0].model_copy(deep=True)
    p.metrics = dict.fromkeys(p.metrics, 60)
    full = analyzer.analyze(p)
    p.metrics["Зумирование"] = None
    partial = analyzer.analyze(p)
    assert full.editing == partial.editing == 60 and partial.confidence < full.confidence
    baseline = scorer.score(p, partial, Weights()).score
    p.filming = 5
    assert scorer.score(p, partial, Weights()).score < baseline
    p.filming = 100
    partial.editing = 12
    assert scorer.score(p, partial, Weights()).score > baseline


def test_weights():
    with pytest.raises(ValidationError):
        Weights(product=20)
    only = Weights(potential=0, format=100, frequency=0, shorts=0, product=0, contact=0)
    p = people[0]
    assert scorer.score(p, analyzer.analyze(p), only).score == 100


@pytest.mark.parametrize(
    "point,level", [(0, 0), (49, 0), (50, 1), (69, 1), (70, 2), (84, 2), (85, 3), (100, 3)]
)
def test_thresholds(point, level):
    assert (
        priority(point)
        == ["Низкий приоритет", "Требует проверки", "Перспективный", "Высокий приоритет"][level]
    )

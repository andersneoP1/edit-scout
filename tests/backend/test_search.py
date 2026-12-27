from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from backend.domain import Candidate, Filters, State, Weights
from backend.fixtures.provider import DemoProvider
from backend.scoring import DemoAnalyzer, DemoScoring
from backend.search import DemoSearch, quality

today = date(2026, 6, 10)
items = []
for index, c in enumerate(DemoProvider().creators(today)):
    a = DemoAnalyzer().analyze(c)
    items.append(
        Candidate(
            creator=c,
            analysis=a,
            match=DemoScoring().score(c, a, Weights()),
            state=State(viewed=index % 2 == 0, excluded=index == 149),
        )
    )
lookup = {i.creator.id: i for i in items}


def search(**kw):
    ids = DemoSearch().find(items + items[:4], Filters(**{"limit": 150, **kw}), today)
    assert len(set(ids)) == len(ids)
    return [lookup[key] for key in ids]


@pytest.mark.parametrize(
    "params,check",
    [
        ({"platform": "YouTube"}, lambda x: x.creator.platform == "YouTube"),
        (
            {"min_followers": 40000, "max_followers": 50000},
            lambda x: 40000 <= x.creator.followers <= 50000,
        ),
        ({"min_views": 7000, "max_views": 18000}, lambda x: 7000 <= x.creator.views <= 18000),
        ({"language": "Русский"}, lambda x: x.creator.language == "Русский"),
        ({"topic": "Бизнес"}, lambda x: x.creator.topic == "Бизнес"),
        ({"days": 6}, lambda x: (today - x.creator.last).days <= 6),
        ({"since": today - timedelta(days=8)}, lambda x: (today - x.creator.last).days <= 8),
        ({"monthly": 10}, lambda x: x.creator.monthly >= 10),
        ({"format": "Интервью"}, lambda x: x.creator.format == "Интервью"),
        ({"editing": "Среднее"}, lambda x: 40 <= x.analysis.editing < 70),
        ({"filming": "Высокое"}, lambda x: x.creator.filming >= 70),
        ({"min_score": 78}, lambda x: x.match.score >= 78),
        ({"unseen": True}, lambda x: not x.state.viewed),
        *[
            ({field: flag}, lambda x, k=field, v=flag: bool(getattr(x.creator, k)) == v)
            for field in ["shorts", "subtitles", "inserts", "product", "contact"]
            for flag in [False, True]
        ],
    ],
)
def test_filters(params, check):
    found = search(**params)
    assert 0 < len(found) < len(search())
    assert all(check(x) for x in found)
    assert found == [x for x in search() if check(x)]


def test_quota_rank_and_exclusion():
    for pct in [0, 20, 60, 90, 100]:
        found = search(instagram=pct, limit=30)
        assert len(found) == 30
        assert sum(x.creator.platform == "Instagram" for x in found) == pct * 30 // 100
        assert found == sorted(found, key=lambda x: -x.match.score)
    assert len(search(min_followers=None, max_followers=None)) == 149
    assert [quality(i) for i in (39, 40, 69, 70)] == ["Низкое", "Среднее", "Среднее", "Высокое"]


def test_query():
    candidate = search()[0]
    assert search(query="@" + candidate.creator.username.upper()) == [candidate]
    assert search(query=candidate.creator.name.lower()) == [candidate]
    assert candidate in search(query=candidate.creator.posts[0].title)
    assert search(query="нет-совпадений") == []


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 155},
        {"min_score": 101},
        {"instagram": -1},
        {"min_views": 90, "max_views": 0},
        {"min_followers": 100, "max_followers": 80},
        {"days": 0},
    ],
)
def test_validation(params):
    with pytest.raises(ValidationError):
        Filters(**params)

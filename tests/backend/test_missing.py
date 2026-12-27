from datetime import date
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.domain import Candidate, Creator, Filters, State, Weights
from backend.fixtures.provider import DemoProvider
from backend.scoring import DemoAnalyzer, DemoScoring
from backend.search import DemoSearch, matches
from backend.storage import Profile, initialize


def candidate(c):
    a = DemoAnalyzer().analyze(c)
    return Candidate(
        creator=c, state=State(), analysis=a, match=DemoScoring().score(c, a, Weights())
    )


def test_missing_is_not_low_or_absent():
    c = Creator(id="missing", name="Проверка", platform="YouTube")
    p = candidate(c)
    assert p.analysis.editing is None and p.analysis.confidence is None and p.match.score is None
    today = date.today()

    def accepts(**kwargs):
        return matches(p, Filters(min_followers=None, max_followers=None, **kwargs), today)

    assert accepts() and accepts(query="проверка")
    for case in [
        {"editing": "Низкое"},
        {"filming": "Низкое"},
        {"monthly": 1},
        {"days": 1},
        {"product": False},
        {"min_score": 1},
        {"min_views": 0},
        {"subtitles": False},
    ]:
        assert not accepts(**case)
    p.creator.availability["product"] = "absent"
    assert accepts(product=False)
    known = candidate(DemoProvider().creators(today)[0])
    assert (
        DemoSearch().find([p, known], Filters(min_followers=None, max_followers=None), today)[-1]
        == "missing"
    )


def test_non_destructive_migration_and_post_evidence():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    db = initialize(path, DemoProvider())
    with Session(db) as s, s.begin():
        profile = s.get(Profile, "demo-001")
        old = profile.data.copy()
        old.pop("availability")
        for post in old["posts"]:
            post.pop("analysis")
        profile.data = old
        profile.state = {"note": "Заметка", "favorite": True}
        s.connection().exec_driver_sql("PRAGMA user_version=0")
    db.dispose()
    for _ in range(2):
        db = initialize(path, DemoProvider())
        with Session(db) as s:
            p = s.get(Profile, "demo-001")
            assert p.state == {"note": "Заметка", "favorite": True}
            posts = Creator.model_validate(p.data).posts
            assert len({str(post.analysis.metrics) for post in posts}) == 3
            assert all(post.analysis.origin == "demo" for post in posts)
        db.dispose()
    path.unlink()

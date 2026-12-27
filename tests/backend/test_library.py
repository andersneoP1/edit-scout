from collections import Counter

import pytest
from pydantic import ValidationError

from backend.live.library import QueryLibrary, query_key
from backend.live.search import JobSpec


def test_balanced_queries():
    lib = QueryLibrary()
    phrases = lib.ordered()
    assert len(lib.topics) >= 15 and len(phrases) >= 300
    assert min(Counter(x.topic for x in phrases).values()) >= 20
    assert len({x.text for x in phrases}) == len(phrases)
    topics = lib.topics[:2]
    assert [p.topic for p in lib.ordered(topics)[:4]] == topics * 2
    assert all(p.active and p.id and p.intent for p in phrases)


def test_diverse_library_and_query_operators():
    phrases = QueryLibrary().ordered()
    assert len(phrases) >= 360
    assert len({tuple(sorted(query_key(p.text).split())) for p in phrases}) == len(phrases)
    assert len({p.intent for p in phrases}) >= 12
    with pytest.raises(ValidationError):
        JobSpec(mode="topic", queries=["Первый год в найме", "Первый  год В НАЙМЕ?"])
    with pytest.raises(ValidationError):
        JobSpec(mode="manual", queries=["..."])
    assert query_key("мой дом -ремонт") != query_key("мой дом ремонт")


def test_old_library_with_punctuation_and_inactive_entries(workdir):
    path = workdir / "phrases.tsv"
    path.write_text(
        "id\ttopic\ttext\tintent\tactive\n"
        "a\tТема\tмой опыт\tопыт\t0\n"
        "b\tТема\tМой опыт!\tопыт\t1\n"
        "c\tТема\tмой опыт\tопыт\t1\n",
        encoding="utf8",
    )
    assert [p.id for p in QueryLibrary(path).ordered()] == ["b"]

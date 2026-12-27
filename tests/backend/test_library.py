from collections import Counter

from backend.live.library import QueryLibrary


def test_balanced_queries():
    lib = QueryLibrary()
    phrases = lib.ordered()
    assert len(lib.topics) >= 15 and len(phrases) >= 300
    assert min(Counter(x.topic for x in phrases).values()) >= 20
    assert len({x.text for x in phrases}) == len(phrases)
    topics = lib.topics[:2]
    assert [p.topic for p in lib.ordered(topics)[:4]] == topics * 2
    assert all(p.active and p.id and p.intent for p in phrases)

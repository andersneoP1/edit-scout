from collections.abc import Sequence
from datetime import date

from .domain import Candidate, Filters, Quality, Weights
from .ports import CandidateRepository, ContentAnalyzer, ScoringService


def evaluate(
    repository: CandidateRepository,
    analyzer: ContentAnalyzer,
    scoring: ScoringService,
    weights: Weights,
) -> list[Candidate]:
    result = []
    for creator, state in repository.all():
        analysis = analyzer.analyze(creator)
        result.append(
            Candidate(
                creator=creator,
                state=state,
                analysis=analysis,
                match=scoring.score(creator, analysis, weights),
            )
        )
    return result


def quality(value: int | None) -> Quality | None:
    if value is None:
        return None
    if value < 40:
        return "Низкое"
    return "Высокое" if value >= 70 else "Среднее"


def normalize(text: str) -> str:
    return text.casefold().replace("ё", "е").replace("@", "")


def matches(item: Candidate, f: Filters, today: date) -> bool:
    c = item.creator
    if (
        item.state.excluded
        or (f.unseen and item.state.viewed)
        or (f.min_score and (item.match.score is None or item.match.score < f.min_score))
    ):
        return False
    for key in ("platform", "language", "topic", "format", "subtitles", "inserts", "shorts"):
        expected = getattr(f, key)
        if expected is not None and expected != getattr(c, key):
            return False
    for key in ("contact", "product"):
        if getattr(f, key) is not None and getattr(f, key) != c.present(key):
            return False
    for low, value, high in [
        (f.min_followers, c.followers, f.max_followers),
        (f.min_views, c.views, f.max_views),
    ]:
        if value is None and (low is not None or high is not None):
            return False
        if (low is not None and value < low) or (high is not None and value > high):
            return False
    if (f.days or f.since) and c.last is None:
        return False
    if f.days and (today - c.last).days > f.days:
        return False
    if f.since and c.last < f.since:
        return False
    if f.monthly and (c.monthly is None or c.monthly < f.monthly):
        return False
    if f.editing and quality(item.analysis.editing) != f.editing:
        return False
    if f.filming and quality(c.filming) != f.filming:
        return False
    if f.query:
        haystack = normalize(
            " ".join(
                [
                    c.name,
                    c.username or "",
                    c.bio or "",
                    c.topic or "",
                    c.format or "",
                    c.product or "",
                    *(p.title for p in c.posts),
                ]
            )
        )
        if not all(word in haystack for word in normalize(f.query).split()):
            return False
    return True


class DemoSearch:
    def find(self, candidates: Sequence[Candidate], filters: Filters, today: date) -> list[str]:
        unique = {item.creator.id: item for item in candidates if matches(item, filters, today)}
        ranked = sorted(
            unique,
            key=lambda key: (unique[key].match.score is None, -(unique[key].match.score or 0)),
        )
        limit = filters.limit
        if filters.platform:
            return ranked[:limit]
        by_platform = {
            p: [key for key in ranked if unique[key].creator.platform == p]
            for p in ("Instagram", "YouTube")
        }
        share = (limit * filters.instagram + 50) // 100
        picked = set(by_platform["Instagram"][:share] + by_platform["YouTube"][: limit - share])
        # Refill a short quota from the other source unless its weight is zero.
        if 0 < filters.instagram < 100:
            for key in ranked:
                if len(picked) >= limit:
                    break
                picked.add(key)
        return [key for key in ranked if key in picked]

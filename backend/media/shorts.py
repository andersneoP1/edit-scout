"""Предложение непрерывных цитат. Получившиеся интервалы не используются для нарезки."""

from dataclasses import dataclass
from statistics import mean

from .editorial import (
    ADVICE,
    DEPENDENT,
    EMOTION,
    EXAMPLE,
    GREETING,
    INSIGHT,
    Sentence,
    key_terms,
    shorten,
    tokens,
)
from .options import AnalysisOptions, Span


class Short(Span):
    title: str
    duration: float
    summary: str
    hook: str
    reason: str
    visual: str
    context: str
    quote: str
    needs_context: bool


@dataclass
class Candidate:
    start: int
    end: int
    rank: float
    reasons: list[str]
    warning: bool


def suggestions(lines: list[Sentence], options: AnalysisOptions, clip: Span):
    for i, first in enumerate(lines):
        if (
            first.start < clip.start
            or not first.complete
            or first.confidence < 0.58
            or len(tokens(first.text)) < 3
        ):
            continue
        if GREETING.search(first.text) or DEPENDENT.match(first.text):
            continue
        strongest = None
        labels = set()
        total_words = 0
        active = 0.0
        for j in range(i, min(len(lines), i + 50)):
            current = lines[j]
            duration = current.end - first.start
            if duration > options.short_max or current.end > clip.end:
                break
            if j > i:
                gap = current.start - lines[j - 1].end
                if gap > 6 or gap < -0.08 or (current.boundary and gap >= 1.5):
                    break
            if not current.complete or current.confidence < 0.38:
                break
            active += current.end - current.start
            total_words += len(tokens(current.text))
            for pattern, kind in [
                (ADVICE, "совет"),
                (EXAMPLE, "пример или история"),
                (EMOTION, "эмоциональная реплика"),
                (INSIGHT, "пояснение или вывод"),
            ]:
                if pattern.search(current.text) and not (pattern is INSIGHT and current.question):
                    labels.add(kind)
            if (
                duration < options.short_min
                or current.question
                or total_words < 12
                or active < duration * 0.58
            ):
                continue
            # Не предлагаем обрывок перед непосредственным возражением или продолжением вопроса.
            next_line = lines[j + 1] if j + 1 < len(lines) else None
            if (
                next_line
                and next_line.start - current.end < 1.5
                and next_line.text.casefold().startswith(
                    (
                        "но ",
                        "однако ",
                        "хотя ",
                        "кроме ",
                        "если только ",
                        "на самом деле ",
                        "вернее ",
                        "точнее ",
                    )
                )
            ):
                continue
            boundary = not next_line or next_line.boundary or next_line.start - current.end >= 1.8
            if not labels and not (first.question and j > i and total_words >= 18):
                continue
            confidence = mean(s.confidence for s in lines[i : j + 1])
            if confidence < 0.64:
                continue
            reasons = (["начальный вопрос и продолжение"] if first.question else []) + sorted(
                labels
            )
            warning = (
                not boundary
                or confidence < 0.8
                or (i > 0 and not first.boundary and lines[i - 1].question)
                or (
                    first.question
                    and next_line is not None
                    and not next_line.boundary
                    and next_line.start - current.end <= 6
                )
            )
            rank = (
                3 * first.question
                + 2 * boundary
                + min(3, len(labels))
                + ("совет" in labels)
                + confidence
            )
            rank += min(1.5, total_words / 30) - warning
            candidate = Candidate(i, j, rank, reasons, warning)
            if strongest is None or strongest.rank < rank:
                strongest = candidate
        if strongest:
            yield strongest


def shortlist(lines: list[Sentence], options: AnalysisOptions, clip: Span):
    choices = sorted(suggestions(lines, options, clip), key=lambda c: (-c.rank, c.start, c.end))
    selected = []
    signatures = []
    for c in choices:
        section = lines[c.start : c.end + 1]
        first, last = section[0], section[-1]
        if any(first.start < earlier.end and last.end > earlier.start for earlier in selected):
            continue
        quote = " ".join(s.text for s in section)
        signature = key_terms(quote)
        if len(signature) < 4 or any(
            len(signature & known) / len(signature | known) > 0.75 for known in signatures
        ):
            continue
        signatures.append(signature)
        visual = (
            "Начните с вопроса на экране. Оставьте место для ответа в нижней трети кадра."
            if first.question
            else "Выделите первую фразу коротким титром. Проверьте поля вертикального кадра."
        )
        if "совет" in c.reasons:
            visual += " Покажите действие отдельным пунктом без сокращения условий."
        elif "пример или история" in c.reasons:
            visual += " При смене действия покажите иллюстрацию примера."
        # Ключевая фраза — дословное предложение из выбранного отрывка.
        statement = max(
            (s for s in section if not s.question),
            key=lambda s: (
                bool(ADVICE.search(s.text)),
                bool(INSIGHT.search(s.text)),
                s is last,
                len(s.text),
            ),
        )
        selected.append(
            Short(
                start=first.start,
                end=last.end,
                duration=round(last.end - first.start, 3),
                title=shorten(first.text, 86),
                summary=statement.text,
                hook=first.text,
                quote=quote,
                reason="В отрывке есть "
                + ", ".join(c.reasons)
                + ". Границы совпадают с распознанными законченными фразами.",
                visual=visual,
                needs_context=c.warning,
                context="Может потребоваться предыдущая или следующая реплика. Сверьте условия и смысл по записи."
                if c.warning
                else "До публикации проверьте соседние фразы, отрицания и оговорки по записи. Расшифровка может ошибаться.",
            )
        )
        if len(selected) == 4:
            break
    return sorted(selected, key=lambda s: s.start)

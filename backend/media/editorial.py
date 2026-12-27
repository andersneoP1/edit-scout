"""Ориентиры для вычитки, без изменения видео и без генерации текста от имени автора."""

import re
from bisect import bisect_left
from dataclasses import dataclass
from itertools import pairwise
from statistics import mean

from .audio import Audio
from .evidence import Event
from .options import Span
from .speech import Transcript

SOURCE = "Faster-Whisper · метки речи"
FINAL = re.compile(r'[.?!…][»”"\']*$')
TOKEN = re.compile(r"[\wёЁ]+(?:-[\wёЁ]+)*")
GREETING = re.compile(
    r"\b(всем привет|здравствуйте|добро пожаловать|меня зовут|подписывайтесь|ставьте лайк|как дела|сегодня (?:мы|я) (?:поговорим|расскажу))\b",
    re.IGNORECASE,
)
QUESTION = re.compile(
    r"^(?:почему|как|когда|сколько|зачем|знаете ли|откуда|что (?:делать|будет|произойдет)|можно ли|кто|како[ейяю]|why|how|when|what)\b",
    re.IGNORECASE,
)
TOPIC = re.compile(
    r"^(?:следующ(?:ий|ая|ее)|перейд[её]м|теперь (?:про|о|поговорим)|другая тема|второй вопрос|далее разбер[её]м|отдельно (?:о|про)|next topic)\b",
    re.IGNORECASE,
)
ADVICE = re.compile(
    r"\b(?:совет\w*|рекоменд\w*|попробуйте|проверьте|сделайте|начните|используйте|составьте|обратите внимание|не стоит|важно|запомните|никогда не|убедитесь|считайте|try|should|make sure)\b",
    re.IGNORECASE,
)
EXAMPLE = re.compile(
    r"\b(?:например|пример\w*|однажды|в первый раз|в первый месяц|в прошлом|как-то раз|мы (?:решили|открыли|сделали|оставили|попробовали|считали|заметили)|я (?:решил\w*|попробовал\w*|понял\w*)|история|for example|once)\b",
    re.IGNORECASE,
)
INSIGHT = re.compile(
    r"\b(?:оказал\w*|в итоге|неожиданно|выяснил\w*|удивил\w*|потому что|почему|секрет|поэтому|с тех пор|благодаря|теперь|если|главное|позвол\w*|вместо|причина|иначе|значит|because|turned out)\b",
    re.IGNORECASE,
)
EMOTION = re.compile(
    r"\b(?:не поверил\w*|никогда не забуду|в восторге|страшно|боял\w*|радост\w*|счастлив\w*|ужас\w*|удивительно|невероятно|стыдно|в шоке)\b",
    re.IGNORECASE,
)
DEPENDENT = re.compile(
    r"^(?:а|и|но|он|она|это|этот|там|вот|его|их|поэтому|однако|они|также|тогда|кстати|то есть|потом|да|нет|второй|следующий|по этой причине|and|it|they|but|so)\b",
    re.IGNORECASE,
)


def tokens(text):
    return [value.casefold().replace("ё", "е") for value in TOKEN.findall(text)]


def key_terms(text):
    skip = {
        "когда",
        "теперь",
        "потому",
        "поэтому",
        "здесь",
        "всего",
        "чтобы",
        "тогда",
        "очень",
        "такой",
        "также",
        "который",
        "можно",
        "этого",
        "будет",
        "давайте",
        "сегодня",
        "после",
        "просто",
        "почему",
    }
    return {t[:6] for t in tokens(text) if len(t) > 3 and t not in skip}


def shorten(text, limit):
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;") + "…"


@dataclass(frozen=True)
class Unit:
    start: float
    end: float
    text: str
    confidence: float
    attached: bool = False


@dataclass(frozen=True)
class Sentence(Unit):
    @property
    def complete(self):
        return bool(FINAL.search(self.text)) and not self.text.endswith(("...", "…"))

    @property
    def question(self):
        return self.text.endswith("?") or bool(QUESTION.search(self.text))

    @property
    def boundary(self):
        return self.question or bool(TOPIC.search(self.text))


def join(units):
    return "".join(("" if u.attached else " ") + u.text for u in units).strip()


def speech_units(transcript: Transcript):
    result = []
    for segment in transcript.segments:
        words = [Unit(w.start, w.end, w.text, w.probability, w.attached) for w in segment.words]
        # Если часть слов потеряна или пропущена, сохраняем сегмент целиком.
        # Делить его время на равные доли означало бы придумывать метки.
        if words and join(words) == segment.text:
            result.extend(words)
        else:
            result.append(
                Unit(
                    segment.start,
                    segment.end,
                    segment.text,
                    max(0.0, min(1.0, 1 + segment.avg_logprob)),
                )
            )
    return result


def sentences(units: list[Unit]):
    batch = []
    result = []

    def flush():
        if batch:
            result.append(
                Sentence(
                    batch[0].start, batch[-1].end, join(batch), mean(u.confidence for u in batch)
                )
            )
            batch.clear()

    for unit in units:
        if batch and (unit.start - batch[-1].end > 1.8 or unit.end - batch[0].start > 40):
            flush()
        batch.append(unit)
        if FINAL.search(unit.text):
            flush()
    flush()
    return result


def event(code, first, last, title, detail, action=None, *, category="issue", certainty="low"):
    return Event(
        code=code,
        category=category,
        start=first.start,
        end=last.end,
        title=title,
        observation=detail,
        source=SOURCE,
        certainty=certainty,
        action=action,
    )


def gaps(units, audio: Audio | None):
    quiet = audio.quiet if audio else []
    ends = [s.end for s in quiet]
    for left, right in pairwise(units):
        duration = right.start - left.end
        if duration < 1.8:
            continue
        index = bisect_left(ends, left.end)
        overlap = 0.0
        while index < len(quiet) and quiet[index].start < right.start:
            s = quiet[index]
            overlap += max(0, min(right.start, s.end) - max(left.end, s.start))
            index += 1
        supported = overlap >= duration * 0.6
        evidence = (
            f"Из них {overlap:.1f} с с низким уровнем звука."
            if supported
            else "На дорожке может быть другой звук или нераспознанная речь."
        )
        yield Event(
            code="speech_pause",
            category="pause",
            start=left.end,
            end=right.start,
            title="Возможная пауза в речи",
            observation=f"Между распознанными словами {duration:.1f} с. {evidence}",
            source=SOURCE + (" и FFmpeg" if supported else ""),
            certainty="medium" if supported else "low",
            action="Прослушайте стык. Если мысль продолжается без смены темы, проверьте более короткую паузу, сохранив естественное дыхание.",
        )


def diction(units):
    labels = [" ".join(tokens(u.text)) for u in units]
    for i, unit in enumerate(units):
        word = labels[i]
        if not word or unit.confidence < 0.45:
            continue
        if (
            i
            and word == labels[i - 1]
            and unit.start - units[i - 1].end < 1
            and not FINAL.search(units[i - 1].text)
        ):
            yield event(
                "repeat",
                units[i - 1],
                unit,
                "Возможный повтор слова",
                f"В расшифровке подряд стоит «{shorten(word, 45)}».",
                "Сверьте со звуком. Если повтор случайный, сравните вариант с одной репликой и проверьте синхронность губ.",
                certainty="medium",
            )
        if (
            word
            in {
                "ну",
                "ээ",
                "э",
                "э-э",
                "э-э-э",
                "эм",
                "um",
                "uh",
            }
            or (
                word in {"короче", "типа", "значит", "собственно", "блин"}
                and unit.text.endswith(",")
                and (
                    i == 0
                    or units[i - 1].text.endswith((",", "!", "?", "."))
                    or unit.start - units[i - 1].end > 0.4
                )
            )
            or (
                i
                and unit.text.endswith(",")
                and " ".join(labels[i - 1 : i + 1])
                in {"как бы", "в общем", "так сказать", "ну вот"}
                and unit.start - units[i - 1].end < 0.5
            )
        ):
            first = units[i - 1] if word in {"бы", "общем", "сказать", "вот"} else unit
            yield event(
                "filler",
                first,
                unit,
                "Возможное слово-паразит",
                f"Распознано «{join([first, unit] if first != unit else [unit])}».",
                "Проверьте функцию слова в предложении. Сравните звучание без него, только если оно не меняет смысл и интонацию.",
            )
        if (
            i + 3 < len(units)
            and unit.end - unit.start < 2
            and labels[i : i + 2] == labels[i + 2 : i + 4]
            and units[i + 3].end - unit.start < 5
        ):
            yield event(
                "restart",
                unit,
                units[i + 3],
                "Возможная повторная попытка начать фразу",
                f"Дважды повторено сочетание «{join(units[i : i + 2])}».",
                "Сопоставьте оба начала на слух и оставьте цельную формулировку, если это действительно оговорка.",
            )


def semantic_events(lines: list[Sentence], clip: Span):
    intro = []
    history = []
    for i, line in enumerate(lines):
        if line.start < clip.start + 25 and GREETING.search(line.text):
            intro.append(line)
        if i and (
            TOPIC.search(line.text) or line.question and line.start - lines[i - 1].end >= 1.5
        ):
            yield event(
                "topic",
                line,
                line,
                "Возможное начало темы",
                f"«{shorten(line.text, 160)}»",
                category="change",
            )
        terms = key_terms(line.text)
        if len(terms) >= 4:
            for prev, other in reversed(history):
                if len(terms & other) / len(terms | other) >= 0.72:
                    yield event(
                        "idea_repeat",
                        line,
                        line,
                        "Похожий тезис уже звучал",
                        f"Совпадают ключевые слова с фразой «{shorten(prev.text, 130)}».",
                        "Сравните фразы с учётом отрицаний. Если вторая ничего не уточняет, проверьте версию с одним тезисом.",
                    )
                    break
            history = (history + [(line, terms)])[-12:]
        if (
            line.complete
            and not line.question
            and line.confidence >= 0.65
            and not DEPENDENT.match(line.text)
            and len(terms) >= 3
            and (ADVICE.search(line.text) or EXAMPLE.search(line.text) or INSIGHT.search(line.text))
        ):
            yield event(
                "thought",
                line,
                line,
                "Возможная самостоятельная мысль",
                f"«{shorten(line.text, 180)}»",
                category="idea",
            )
    if clip.start < 1 and intro and intro[0].start <= 6 and intro[-1].end - intro[0].start >= 15:
        yield event(
            "intro",
            intro[0],
            intro[-1],
            "Длинное вступление с приветствием",
            f"В первые {intro[-1].end:.0f} с есть приветствие или представление.",
            "Сравните начало с вариантом, где перед представлением сразу звучит главная мысль. Сохраните важные оговорки.",
        )


def review(transcript: Transcript, audio: Audio | None, clip: Span):
    units = speech_units(transcript)
    lines = sentences(units)
    notes = [*gaps(units, audio), *diction(units), *semantic_events(lines, clip)]
    return lines, sorted(notes, key=lambda e: (e.start, e.code))

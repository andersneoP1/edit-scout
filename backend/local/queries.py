"""Фразы по критериям владельца. Никаких обращений к результатам или API YouTube."""

import json
import re
import unicodedata
from difflib import SequenceMatcher
from time import perf_counter
from typing import Annotated, Literal

from pydantic import Field, ValidationError, model_validator

from .ollama import LLMProvider, LocalError, Structured
from .settings import AISettings

Word = Annotated[str, Field(min_length=1, max_length=50)]
Phrase = Annotated[str, Field(min_length=1, max_length=200)]


class QueryRequest(Structured):
    topic: str = Field(min_length=1, max_length=100)
    description: str = Field("", max_length=500)
    language: Literal["ru", "en"] = "ru"
    count: int = Field(5, ge=1, le=25)
    format: str = Field("Разговорное видео", min_length=1, max_length=70)
    intent: str = Field("Личный опыт", min_length=1, max_length=70)
    diversity: Literal["low", "medium", "high"] = "medium"
    exclude: list[Word] = Field(default_factory=list, max_length=15)
    keywords: list[Word] = Field(default_factory=list, max_length=15)
    avoid: list[Phrase] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def bounded_criteria(self):
        if not normalize(self.topic) or any(not normalize(s) for s in self.keywords + self.exclude):
            raise ValueError("Проверьте тему и ключевые слова.")
        if sum(map(len, self.keywords + self.exclude)) > 500:
            raise ValueError("Сократите списки слов.")
        return self


class Candidate(Structured):
    text: str
    topic: str
    intent: str
    reason: str


class Suggestion(Candidate):
    text: str = Field(min_length=5, max_length=120)
    topic: str = Field(min_length=1, max_length=100)
    intent: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=5, max_length=240)


class Sheet(Structured):
    items: list[Candidate] = Field(max_length=32)


class Suggestions(Structured):
    items: list[Suggestion]
    rejected: int
    duration_ms: int
    model: str


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")
    return " ".join(re.findall(r"[^\W_]+", text))


def too_close(left: str, right: str) -> bool:
    if not left or not right:
        return True
    a, b = set(left.split()), set(right.split())
    return len(a & b) / len(a | b) >= 0.8 or SequenceMatcher(None, left, right).ratio() >= 0.91


def language_matches(text, language):
    letters = sum(ch.isalpha() for ch in text)
    if language == "en":
        return letters >= 4 and len(re.findall(r"[a-z]", text.lower())) == letters
    return letters >= 4 and len(re.findall(r"[а-яё]", text.lower())) / letters >= 0.60


# В ответах не требуются цифры, имена каналов, контакты или ссылки.
UNSAFE = re.compile(
    r"[\d@%#<>/\\|{}$\r\n]|https?:|www\.|\w\.\w|(?:\.|:)\s*(?:ru|com)\b", re.IGNORECASE
)


def validate_idea(candidate, settings, previous) -> Suggestion | None:
    try:
        item = Suggestion.model_validate(candidate.model_dump())
    except ValidationError:
        return None
    if any(
        UNSAFE.search(v)
        or any(ch.isalpha() and not re.fullmatch(r"[а-яёa-z]", ch.lower()) for ch in v)
        for v in item.model_dump().values()
    ):
        return None
    clean = " ".join(item.text.split()).strip(' «»"')
    if len(clean) < 5:
        return None
    item.text = clean
    # Тематическая метка всегда совпадает с вводом. Не сохраняем опечатки модели.
    item.topic = settings.topic
    query = normalize(item.text)
    if len(query.split()) < 2 or not language_matches(query, settings.language):
        return None
    if not all(normalize(v) for v in (item.topic, item.intent, item.reason)):
        return None
    roots = [word[:5] for word in query.split() if len(word) >= 5]
    if len(set(roots)) != len(roots):
        return None
    if any(f" {normalize(word)} " in f" {query} " for word in settings.exclude):
        return None
    if any(too_close(query, old) for old in previous):
        return None
    return item


def prompt_for(spec, count, avoid, context):
    diversity = {
        "low": "Разные вопросы об одной узкой задаче.",
        "medium": "Варьируй ситуации, формулировки и точки зрения.",
        "high": "Меняй поднишу и сюжет для каждого запроса.",
    }[spec.diversity]
    examples = []
    available = 250 if context <= 2048 else 750
    for old in reversed(avoid):
        if len(old) > available:
            break
        available -= len(old)
        examples.append(old)
    criteria = spec.model_dump(exclude={"count", "avoid", "diversity", "language"})
    criteria["уже были"] = examples
    if spec.language == "en":
        return (
            f"Write exactly {count} natural English search queries for videos. "
            "The text field must be written in English only, even if the input is Russian. "
            "Each query should be a specific topic-related title or question, four to nine words. "
            "Use the format, intent and keywords but avoid exclude and previous queries. "
            "Vary your examples and avoid claims, names, links, contacts, numbers and statistics. "
            "Write the other fields in Russian: topic, intent and reason (brief rationale). "
            "Requested variation: "
            + spec.diversity
            + ".\nCriteria: "
            + json.dumps(criteria, ensure_ascii=False)
            + "\nRemember, the search query itself must be in English. Use Latin letters in text."
        )
    return (
        f"Придумай ровно {count} поисковых фраз для поиска видео по критериям. "
        "Поле text на русском языке. Пиши как живой человек в строке поиска, "
        "от четырёх до девяти слов, без кавычек, меток и рекламы. "
        "Представь, как автор назвал бы ролик. Для опыта пиши от первого лица, "
        "для объяснения задавай прямой вопрос о предмете. "
        "В каждом text назови характерный для темы объект, действие или профессию. "
        "Сама фраза без контекста должна ясно указывать на нишу. Не пиши общих слов о старте, "
        "успехе, мотивации и личном пути. Выбери разные аспекты темы, например инструменты, "
        "ошибки, детали процесса, выбор между вариантами, разбор ситуации. "
        "Не повторяй один сюжет разными словами. Меняй первые слова. "
        "Не перечисляй ключи подряд, избегай повтора однокоренных слов и клише. "
        "Соблюдай роли из описания: кто объясняет и чью проблему решает. "
        "Не дописывай формат, название профессии и намерение механически. "
        "Остальные поля на русском. topic — точно как в критериях, intent — цель в двух-трёх словах, "
        "reason — зачем искать такой сюжет, одна короткая фраза до десяти слов. "
        "Не придумывай авторов. Никаких имён, ссылок, контактов, чисел, статистики и повторов. "
        "Исключи слова из exclude. Учитывай keywords. "
        + diversity
        + "\nКритерии:\n"
        + json.dumps(criteria, ensure_ascii=False)
    )


async def generate_queries(
    provider: LLMProvider, settings: AISettings, spec: QueryRequest, *, progress=None
) -> Suggestions:
    start = perf_counter()
    items = []
    rejected = 0
    avoid = spec.avoid.copy()
    previous = [key for value in avoid if (key := normalize(value))]
    batch = 5 if settings.context <= 2048 else 10
    # Один дополнительный пакет при отбраковке. Не повторять бесконечно пустой ответ.
    attempts = (spec.count + batch - 1) // batch + 1
    for _ in range(attempts):
        count = min(batch, spec.count - len(items))
        if not count:
            break
        if progress:
            progress.step("Генерация фраз", len(items), spec.count)
        result = await provider.generate(
            settings,
            prompt_for(spec, count, avoid, settings.context),
            Sheet,
            limit=180 + count * 152,
            temperature=0.55,
        )
        for proposed in result.output.items:
            item = validate_idea(proposed, spec, previous)
            if not item:
                rejected += 1
                continue
            avoid.append(item.text)
            previous.append(normalize(item.text))
            items.append(item)
            if len(items) == spec.count:
                break
    if not items:
        raise LocalError("Ни одна фраза не прошла проверку. Уточните критерии и исключения.")
    if progress:
        progress.step("Проверка фраз", len(items), spec.count)
    return Suggestions(
        items=items,
        rejected=rejected,
        duration_ms=round((perf_counter() - start) * 1000),
        model=settings.model,
    )

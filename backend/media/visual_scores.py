"""Сопоставление ограниченной выборки. Невидимый на снимках элемент не считается отсутствующим."""

from collections import Counter
from statistics import mean

from .editorial import ADVICE, EXAMPLE, Sentence
from .evidence import Event
from .rating import criterion
from .scenes import Scenes
from .vision import Vision

TEXT = {"разборчив": 84, "мелкий": 48, "сливается с фоном": 28, "обрезан": 30}
CAPTIONS = {"на подложке": 78, "без подложки": 78, "мелкие": 45, "закрывают объект": 35}
LAYOUT = {"уравновешено": 82, "тесно": 53, "обрезан объект": 37, "перегружено": 44}
LIGHT = {"ровный свет": 82, "темно": 44, "пересвет": 35, "жёсткие тени": 53}
SOURCE = "Модель зрения · выборка кадров"


def coverage(observed, planned):
    return min(85, 100 * observed / max(3, planned))


def visual_scores(vision: Vision | None, scenes: Scenes | None, lines: list[Sentence]):
    frames = vision.frames if vision else []
    if not frames:
        for key in (
            "captions",
            "readability",
            "composition",
            "color",
            "consistency",
            "inserts",
            "motion",
        ):
            yield criterion(
                key,
                SOURCE,
                "Нет наблюдений модели по кадрам.",
                "Нужна выборка изображений. По метаданным и скорости смены сцен этот признак определить нельзя.",
            )
        return
    source = vision.model
    for code, key, table, why in (
        (
            "captions",
            "subtitles",
            CAPTIONS,
            "Проверяем только видимое оформление. Подложка сама по себе не даёт преимущества. Синхронность требует просмотра.",
        ),
        (
            "readability",
            "text",
            TEXT,
            "Разборчивость в уменьшенной копии может отличаться от оригинала. Кадры без обнаруженного текста не учитываются.",
        ),
        (
            "composition",
            "layout",
            LAYOUT,
            "Ориентир по балансу элементов и границам кадра. Выбор необычного ракурса может быть осознанным.",
        ),
        (
            "color",
            "light",
            LIGHT,
            "Проверяются заметные проблемы экспозиции и контраста на съёмке. Цветовые предпочтения и графические фоны не оцениваются.",
        ),
    ):
        observations = [f for f in frames if f.value(key) in table]
        times = [f.time for f in observations]
        if len(observations) < 2:
            yield criterion(
                code,
                source,
                f"Подходящих кадров — {len(times)} из {len(frames)}.",
                "Нужны минимум два наблюдения. Отсутствие признака на выборке не снижает балл.",
                times=times,
            )
            continue
        counts = Counter(f.value(key) for f in observations)
        measures = [
            table[f.value(key)] - 15 * (code == "color" and f.value("contrast") == "сливается")
            for f in observations
        ]
        confidence = mean(38 if f.findings[key].certainty == "low" else 58 for f in observations)
        risks = [f for f in observations if f.findings[key].action]
        action = risks[0].findings[key].action if risks else None
        if code == "color" and not risks:
            risks = [f for f in observations if f.value("contrast") == "сливается"]
            action = risks[0].findings["contrast"].action if risks else None
        yield criterion(
            code,
            source,
            ", ".join(f"{value} — {n}" for value, n in counts.items()) + ".",
            why,
            score=mean(measures),
            coverage=coverage(len(observations), vision.planned),
            confidence=confidence,
            action=action,
            times=[f.time for f in risks] or times,
        )
    yield consistency(vision)
    inserts = [f for f in frames if "insert" in f.findings]
    if len(inserts) < 2 or not lines:
        yield criterion(
            "inserts",
            source,
            f"Возможных вставок среди выбранных кадров — {len(inserts)}.",
            "Нужны как минимум две вероятные вставки и речь рядом. Отсутствие вставок не штрафуется.",
            times=[f.time for f in inserts],
        )
    else:
        related = [
            f
            for f in inserts
            if any(
                s.start - 2 <= f.time <= s.end + 2
                and (EXAMPLE.search(s.text) or ADVICE.search(s.text))
                for s in lines
            )
        ]
        clear = sum(
            f.value("text") not in ("мелкий", "сливается с фоном", "обрезан") for f in inserts
        )
        yield criterion(
            "inserts",
            source + " + Faster-Whisper",
            f"Около совета или примера отмечено {len(related)} из {len(inserts)} вероятных вставок.",
            "Проверяется близость к пояснению в пределах двух секунд и отсутствие явных помех чтению. Смысловую связь нужно подтвердить вручную.",
            score=50 + (25 * len(related) + 10 * clear) / len(inserts),
            coverage=35,
            confidence=30,
            action="Сопоставьте содержание каждой предполагаемой вставки с репликой."
            if len(related) < len(inserts)
            else None,
            times=[f.time for f in inserts],
        )
    runs = scenes.localized_motion if scenes else []
    animated = [
        f
        for f in frames
        if f.value("scene") == "слайд"
        and f.value("graphics") in ("иллюстрация", "схема или данные")
        and f.value("layout") in LAYOUT
        and any(s.start <= f.time < s.end for s in runs)
    ]
    if len(animated) < 2:
        yield criterion(
            "motion",
            source + " + OpenCV",
            f"Графических кадров с локальным движением — {len(animated)}.",
            "По отдельным статичным иллюстрациям качество движения неизвестно.",
            times=[f.time for f in animated],
        )
    else:
        yield criterion(
            "motion",
            source + " + OpenCV",
            f"Локальное движение совпало с графикой на {len(animated)} снимках.",
            "Ориентир по композиции движущихся слайдов. Плавность анимации, причину движения и тайминг необходимо проверять на видео.",
            score=mean(LAYOUT[f.value("layout")] for f in animated),
            coverage=35,
            confidence=30,
            action="Просмотрите движущуюся графику на исходной скорости. Проверьте, не теряется ли акцент при движении.",
            times=[f.time for f in animated],
        )


def consistency(vision: Vision):
    frames = [
        f for f in vision.frames if f.value("scene") != "неясно" and f.value("layout") in LAYOUT
    ]
    if frames:
        common = Counter(f.value("scene") for f in frames).most_common(1)[0][0]
        frames = [f for f in frames if f.value("scene") == common]
    if len(frames) < 3:
        return criterion(
            "consistency",
            vision.model,
            f"Сопоставимых снимков одного типа — {len(frames)}.",
            "Для сравнения стиля нужны хотя бы три кадра одного типа.",
        )
    pairs = Counter(
        (f.value("layout"), f.value("focus")) for f in frames if f.value("focus") != "неясно"
    )
    if sum(pairs.values()) < 3:
        return criterion(
            "consistency",
            vision.model,
            "Главный акцент определён менее чем на трёх снимках.",
            "Не хватает данных для сопоставления оформления.",
        )
    key, count = pairs.most_common(1)[0]
    ratio = count / sum(pairs.values())
    return criterion(
        "consistency",
        vision.model,
        f"Сочетание «{key[0]}» и «{key[1]}» встречается на {count} из {sum(pairs.values())} сопоставимых снимков.",
        "Сравниваются композиция и акцент кадров одного типа. Смена палитры не штрафуется, единообразие само по себе не гарантирует качества.",
        score=48 + 34 * ratio,
        coverage=coverage(sum(pairs.values()), vision.planned),
        confidence=47,
        action="Сверьте смену оформления со сменой темы. Проверьте повторяемость опорных полей."
        if ratio < 0.5
        else None,
        times=[f.time for f in frames],
    )


def visual_events(vision: Vision | None):
    for frame in vision.frames if vision else ():
        for key, finding in frame.findings.items():
            if not finding.action:
                continue
            yield Event(
                code=key,
                category="idea" if key in {"crop", "insert", "space"} else "issue",
                start=frame.time,
                title=f"{finding.label} · {finding.value}",
                observation=finding.explanation,
                action=finding.action,
                certainty=finding.certainty,
                source=finding.source,
            )

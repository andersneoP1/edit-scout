"""Одно изображение за запрос. Ни распознавания личности, ни произвольного текста из кадра."""

import asyncio
import time
from pathlib import Path
from typing import Literal

from ..domain import Model
from ..local.ollama import InferenceCancelled, LLMProvider, LocalError, MemoryPressure, Structured
from ..local.queue import Progress
from ..local.resources import PROFILES, ResourceMonitor, bounded
from ..local.settings import AISettings
from .evidence import Certainty
from .probe import MediaInfo
from .scenes import FrameTime, extract


class Reading(Structured):
    scene: Literal[
        "человек крупно",
        "человек в окружении",
        "несколько людей",
        "слайд",
        "экран",
        "предметы",
        "пейзаж",
        "неясно",
    ]
    person: Literal["слева", "по центру", "справа", "несколько", "не видно", "неясно"]
    space: Literal["слева", "справа", "сверху", "снизу", "между объектами", "мало места", "неясно"]
    layout: Literal["уравновешено", "тесно", "обрезан объект", "перегружено", "неясно"]
    crop: Literal[
        "по центру",
        "сдвиг влево",
        "сдвиг вправо",
        "нужна перекомпоновка",
        "уже вертикальный",
        "неясно",
    ]
    light: Literal["ровный свет", "темно", "пересвет", "жёсткие тени", "графический фон", "неясно"]
    contrast: Literal["выраженный", "мягкий", "сливается", "неясно"]
    palette: Literal["тёплая", "холодная", "нейтральная", "смешанная", "монохромная", "неясно"]
    text: Literal["разборчив", "мелкий", "сливается с фоном", "обрезан", "не видно", "неясно"]
    subtitles: Literal[
        "на подложке", "без подложки", "мелкие", "закрывают объект", "не видно", "неясно"
    ]
    graphics: Literal["схема или данные", "иллюстрация", "декор", "не видно", "неясно"]
    focus: Literal["человек", "текст", "предмет", "иллюстрация", "нет акцента", "неясно"]
    distraction: Literal["фон", "лишний текст", "яркая деталь", "перекрытие", "не видно", "неясно"]
    certainty: Literal["низкая", "средняя", "высокая"]


def prompt():
    fields = Reading.model_json_schema()["properties"]
    options = "\n".join(f"{key} — {' / '.join(prop['enum'])}" for key, prop in fields.items())
    return (
        "Разбери только один видимый кадр для монтажёра. Не определяй личность. "
        "Не предполагай смену сцен, анимацию или события до и после него. "
        "Оцени положение человека, свободное место, композицию, возможность кадрирования в вертикаль 9×16 без потери смысла, "
        "свет, контраст, палитру, читаемость текста, субтитры, графику, главный акцент и помехи. "
        "Для слайда с надписью без людей поставь person «не видно» и light «графический фон». "
        "Если слева текст, а справа иллюстрация, для 9×16 нужна перекомпоновка, свободное место может быть между объектами. "
        "Заголовок слайда не является субтитром. Субтитры — отдельная строка реплики, обычно внизу. "
        "Считай элемент помехой только при явном перекрытии или конкуренции с главным объектом. Служебная подпись сама по себе допустима. "
        "При сомнении выбирай «неясно». Выбери ровно одно допустимое значение каждого поля JSON.\n"
        + options
    )


class Finding(Model):
    label: str
    value: str
    explanation: str
    action: str | None = None
    certainty: Certainty
    source: str


class VisualFrame(Model):
    time: float
    reason: str
    edge: int
    context: int
    duration_ms: int
    load_ms: float | None
    tokens: int | None
    findings: dict[str, Finding]

    def value(self, key):
        return self.findings[key].value


class Vision(Model):
    model: str
    planned: int
    failed: int
    frames: list[VisualFrame]


# Объяснения привязаны к выбранному признаку. Произвольные утверждения
# модели о личности, речи или действиях между кадрами не попадают в отчёт.
LABELS = {
    "scene": ("Содержание", "Выбран вероятный тип изображения по видимым объектам."),
    "person": ("Положение человека", "Позиция оценена относительно границ этого кадра."),
    "space": (
        "Свободное место",
        "Это вероятная область для размещения подписи. Проверьте её на движении.",
    ),
    "layout": (
        "Композиция",
        "Учитываются поля, визуальный вес объектов и их пересечение с краями.",
    ),
    "crop": (
        "Вертикаль 9×16",
        "Оценка того, поместится ли основной объект в узком вертикальном окне.",
    ),
    "light": ("Свет", "Визуальное впечатление от светлых и тёмных областей изображения."),
    "contrast": ("Контраст", "Оценивается отделение главного элемента от фона."),
    "palette": ("Палитра", "Впечатление от преобладающих оттенков в выборке одного кадра."),
    "text": ("Читаемость текста", "Оценка относится к видимым надписям в уменьшенном кадре."),
    "subtitles": (
        "Возможные субтитры",
        "Отдельная строка похожа на субтитры. Синхронность с речью не проверялась.",
    ),
    "graphics": (
        "Графика",
        "Видимый графический элемент может поддерживать объяснение. Движение по снимку не определяется.",
    ),
    "focus": ("Главный акцент", "Элемент, который вероятнее всего первым привлекает внимание."),
    "distraction": (
        "Возможная помеха",
        "Отмеченный элемент может конкурировать с главным объектом.",
    ),
}

ACTIONS = {
    "тесно": "Проверьте вариант с большим полем вокруг объекта.",
    "обрезан объект": "Уменьшите масштаб для проверки границы основного объекта.",
    "перегружено": "Сравните кадр с версией, где второстепенные элементы появляются по очереди.",
    "нужна перекомпоновка": "Разместите заголовок и иллюстрацию друг под другом. Проверьте края макета 9×16.",
    "сдвиг влево": "Проверьте вертикальное окно со смещением влево и сохранность подписей.",
    "сдвиг вправо": "Проверьте вертикальное окно со смещением вправо и сохранность подписей.",
    "мало места": "Проверьте подпись на отдельной плашке за пределами объекта.",
    "темно": "Проверьте детали в тенях на исходнике до коррекции экспозиции.",
    "пересвет": "Сравните светлые участки с исходником по осциллограмме яркости.",
    "жёсткие тени": "Проверьте, сохраняются ли детали в тенях при локальном осветлении.",
    "сливается": "Сравните отделение главного объекта при локальной коррекции контраста.",
    "мелкий": "Откройте кадр на телефоне и сравните с увеличенным кеглем.",
    "сливается с фоном": "Проверьте подложку или более контрастный цвет надписи.",
    "обрезан": "Сдвиньте надпись внутрь безопасного поля и проверьте обрезку на телефоне.",
    "мелкие": "Проверьте субтитры в увеличенном размере на мобильном экране.",
    "закрывают объект": "Сместите строку субтитров за пределы главного объекта.",
    "нет акцента": "Выберите один главный объект и проверьте, помогает ли ослабление остальных.",
    "фон": "Сравните вариант с менее контрастным фоном.",
    "лишний текст": "Попробуйте разделить сообщение на два последовательных титра.",
    "яркая деталь": "Сравните кадр с локально уменьшенной яркостью отвлекающей детали.",
    "перекрытие": "Разведите перекрывающиеся элементы по разным областям кадра.",
}


def crop_share(jpeg: bytes):
    """Доля контуров внутри лучшей полосы 9×16. Не определяет важность объектов."""
    try:
        import cv2
        import numpy as np
    except (OSError, ImportError):
        return None
    try:
        frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if frame is None:
            return None
        h, w = frame.shape
        width = round(h * 9 / 16)
        if not 0 < width < w:
            return None
        contours = (cv2.Canny(frame, 60, 140) != 0).sum(axis=0)
        if contours.sum() < 100:
            return None
        counts = np.convolve(contours, np.ones(width), mode="valid")
        return float(counts.max() / contours.sum())
    except cv2.error:
        return None


def describe(reading: Reading, source: str, orientation: str, share: float | None):
    findings = {}
    # Самооценка модели не является гарантией достоверности.
    confidence: Certainty = "low" if reading.certainty == "низкая" else "medium"
    for key, (label, why) in LABELS.items():
        value = getattr(reading, key)
        if value == "неясно":
            why = "По этому кадру уверенно определить признак не удалось."
        elif value == "не видно":
            why = "На этом снимке элемент не распознан. В других частях видео он может присутствовать."
        findings[key] = Finding(
            label=label,
            value=value,
            explanation=why,
            action=ACTIONS.get(value),
            certainty="low"
            if value == "неясно" or key in {"crop", "space", "distraction", "subtitles"}
            else confidence,
            source=source,
        )
    if reading.scene == "человек крупно" and reading.person not in (
        "не видно",
        "несколько",
        "неясно",
    ):
        findings[
            "scene"
        ].explanation = (
            "Похоже на формат «говорящая голова». По снимку нельзя подтвердить факт речи."
        )
    if orientation == "vertical":
        findings["crop"] = Finding(
            label="Вертикаль 9×16",
            value="уже вертикальный",
            explanation="Высота изображения больше ширины. Точные пропорции указаны в метаданных.",
            certainty="high",
            source="FFprobe",
        )
    elif (
        share is not None
        and share < 0.62
        and reading.scene in ("слайд", "экран")
        and reading.text not in ("неясно", "не видно")
    ):
        findings["crop"] = Finding(
            label="Вертикаль 9×16",
            value="нужна перекомпоновка",
            explanation=f"Даже в лучшей полосе 9×16 остаётся около {share:.0%} контуров. Модель предлагает вариант «{reading.crop}». Контуры не измеряют важность объектов.",
            action=ACTIONS["нужна перекомпоновка"],
            certainty="medium",
            source=source + " + OpenCV",
        )
    elif reading.crop == "уже вертикальный":
        findings["crop"] = Finding(
            label="Вертикаль 9×16",
            value="неясно",
            explanation="Вывод модели расходится с размерами исходника.",
            certainty="low",
            source=source + " + FFprobe",
        )
    return findings


async def inspect_frames(
    path: Path,
    info: MediaInfo,
    times: list[FrameTime],
    settings: AISettings,
    provider: LLMProvider,
    monitor: ResourceMonitor,
    progress: Progress,
):
    settings = bounded(settings)
    result = Vision(model=settings.model, planned=len(times), failed=0, frames=[])
    pending = times[:]
    consecutive = 0
    reduced = False
    description = prompt()
    while pending:
        point = pending.pop(0)
        progress.step("Визуальный анализ", len(result.frames) + result.failed, result.planned)
        gpu = (await monitor.read()).get("gpu") or {}
        if (gpu.get("temperature") or 0) >= 78:
            progress.notice(
                "Визуальный анализ остановлен из-за температуры GPU. Остальные измерения сохранены."
            )
            break
        if gpu.get("free_mib") is not None and gpu["free_mib"] < 450 and not reduced:
            reduced = True
            progress.notice(
                "Мало свободной видеопамяти. Уменьшены разрешение, контекст и выборка кадров."
            )
        if reduced:
            settings = settings.model_copy(update={"profile": "eco", "context": 2048})
            if len(result.frames) >= 3:
                break
        edge = PROFILES[settings.profile].edge
        started = time.monotonic()
        try:
            jpeg = await extract(path, info, point.time, edge)
            reply = await provider.generate(
                settings, description, Reading, image=jpeg, limit=340, temperature=0
            )
            share = await asyncio.to_thread(crop_share, jpeg)
            findings = describe(reply.output, settings.model, info.orientation, share)
            result.frames.append(
                VisualFrame(
                    time=point.time,
                    reason=point.reason,
                    edge=edge,
                    context=settings.context,
                    duration_ms=round(1000 * (time.monotonic() - started)),
                    load_ms=reply.load_ms,
                    tokens=reply.tokens,
                    findings=findings,
                )
            )
            consecutive = 0
        except InferenceCancelled:
            raise
        except MemoryPressure:
            if reduced or settings.profile == "eco":
                progress.notice("Недостаточно памяти для изображения даже в экономичном режиме.")
                result.failed += 1
                break
            progress.notice(
                "Модель сообщила о нехватке памяти. Повтор со сниженным разрешением и контекстом 2048."
            )
            reduced = True
            pending.insert(0, point)
            continue
        except LocalError as error:
            result.failed += 1
            consecutive += 1
            progress.notice(str(error))
            if consecutive >= 2:
                progress.notice("Две последовательные ошибки. Оставшиеся кадры пропущены.")
                break
        progress.step("Визуальный анализ", len(result.frames) + result.failed, result.planned)
    infer_inserts(result)
    return result


def infer_inserts(result: Vision):
    people = {"человек крупно", "человек в окружении", "несколько людей"}
    for left, middle, right in zip(
        result.frames, result.frames[1:], result.frames[2:], strict=False
    ):
        if (
            right.time - left.time <= 40
            and left.value("scene") in people
            and right.value("scene") in people
            and middle.value("scene") in ("слайд", "предметы", "экран", "пейзаж")
            and middle.value("person") == "не видно"
        ):
            middle.findings["insert"] = Finding(
                label="Возможная вставка",
                value="смена типа кадра",
                explanation=f"В выборке на {left.time:g} и {right.time:g} с видны люди. Здесь тип изображения отличается. Границы и назначение вставки требуют просмотра.",
                action="Сверьте момент пояснения со звуком и проверьте, хватает ли времени рассмотреть объект.",
                source=result.model + " · сопоставление трёх снимков",
                certainty="low",
            )

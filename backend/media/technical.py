"""Измеряемые признаки картинки и звука отдельно от показаний моделей."""

from itertools import pairwise

from .audio import Audio
from .evidence import Event
from .options import Span
from .probe import MediaInfo
from .rating import criterion
from .scenes import Scenes

AUDIO = "FFmpeg · astats и ebur128"


def quiet_holds(static: list[Span], quiet: list[Span]):
    j = 0
    for still in static:
        while j < len(quiet) and quiet[j].end <= still.start:
            j += 1
        for i in range(j, len(quiet)):
            moment = quiet[i]
            if moment.start >= still.end:
                break
            a, b = max(still.start, moment.start), min(still.end, moment.end)
            if b - a >= 2:
                yield Span(start=a, end=b)


def picture_scores(clip: Span, scenes: Scenes | None, audio: Audio | None):
    if not scenes:
        for code in ("pace", "transitions", "zoom"):
            yield criterion(
                code,
                "Видеоряд",
                "Измерений кадра нет.",
                "Не удалось получить сопоставимую последовательность кадров.",
            )
        return
    source = scenes.method
    holds = list(quiet_holds(scenes.static, audio.quiet)) if audio else []
    silent_seconds = sum(s.length for s in holds)
    motion = sum(s.length for s in scenes.static)
    evidence = f"Изменений — {len(scenes.changes)}. Медиана сцены {scenes.median:g} с. Статика {motion:.1f} с."
    if (
        clip.length < 15
        or scenes.fps < 1
        or not audio
        or audio.silent
        or audio.duration < 0.8 * clip.length
    ):
        yield criterion(
            "pace",
            source,
            evidence,
            "Для оценки совпадений статики и тишины нужны от 15 с с измеримым звуком и частота выборки от 1 кадра/с.",
        )
    else:
        yield criterion(
            "pace",
            source + " · звук и изображение",
            evidence + f" Тихая статика от двух секунд занимает {silent_seconds:.1f} с.",
            "Оцениваются затяжные совпадения статики и тихого звука. Частые изменения сами по себе не дают прибавки.",
            score=80 - 170 * silent_seconds / clip.length,
            confidence=54,
            coverage=min(85, clip.length * 3),
            times=[s.start for s in holds],
            action="Пересмотрите неподвижный тихий участок. Оставьте время на чтение, если на экране есть важный текст."
            if holds
            else None,
        )
    inner = scenes.scenes[1:-1]
    brief = [s for s in inner if s.length < 0.55]
    if len(inner) < 2 or scenes.fps < 3:
        yield criterion(
            "transitions",
            source,
            evidence,
            "Для проверки коротких промежутков нужны от трёх заметных изменений и выборка от 3 кадров/с.",
        )
    else:
        yield criterion(
            "transitions",
            source,
            f"Между соседними изменениями менее 0,55 с в {len(brief)} из {len(inner)} случаев.",
            "Проверяется риск краткой вспышки между двумя изменениями. Покадровую точность склейки и художественный замысел нужно проверить вручную.",
            score=76 - 55 * len(brief) / len(inner),
            coverage=50,
            confidence=38,
            times=[s.start for s in brief or inner],
            action="Просмотрите короткие интервалы покадрово и проверьте, нет ли одиночного чужого кадра."
            if brief
            else None,
        )
    zooms = scenes.zooms
    flips = [
        b for a, b in pairwise(zooms) if b.start - a.end < 1 and (a.factor - 1) * (b.factor - 1) < 0
    ]
    if len(zooms) < 2:
        yield criterion(
            "zoom",
            source,
            f"Вероятных изменений масштаба — {len(zooms)}.",
            "Нужны повторные измерения масштаба. Без них оценка неизвестна. Движение камеры может выглядеть как зум.",
            times=[s.start for s in zooms],
        )
    else:
        yield criterion(
            "zoom",
            source,
            f"Изменений масштаба — {len(zooms)}, быстрых смен направления — {len(flips)}.",
            "Ориентир по частым разворотам масштаба в пределах секунды. Причину движения и связь с акцентом речи проверьте вручную.",
            score=72 - 38 * len(flips) / (len(zooms) - 1),
            coverage=38,
            confidence=30,
            times=[s.start for s in flips or zooms],
            action="Сравните быстрый откат масштаба с неподвижным вариантом и проверьте его связь с речью."
            if flips
            else None,
        )


def sound_score(info: MediaInfo, clip: Span, audio: Audio | None):
    if not info.audio:
        return criterion(
            "sound",
            "FFprobe",
            "Нет звуковой дорожки.",
            "Критерий исключён из расчёта.",
            excluded=True,
        )
    if not audio or audio.silent or audio.duration < 3 or audio.rms_db is None:
        return criterion(
            "sound",
            AUDIO,
            "Нет трёх секунд измеримого материала."
            if not audio or not audio.silent
            else "Сигнал отсутствует.",
            "Проверьте, предусмотрен ли в этом месте звук.",
        )
    clipping = sum(c.length for c in audio.clipping)
    level = audio.lufs
    level_penalty = 0 if level is None else min(25, max(-28 - level, level + 12, 0) * 2)
    jump_penalty = min(28, len(audio.jumps) * 12 * 60 / max(60, audio.duration))
    peak_penalty = min(45, 20 + 120 * clipping / audio.duration) if clipping else 0
    rms = f"RMS {audio.rms_db:g} дБFS"
    summary = f"{level:g} LUFS, {rms}" if level is not None else rms
    action = None
    if clipping:
        action = "Начните с прослушивания пиков. Сверьте с исходной дорожкой до усиления, тихий дубль может сохранить неискажённый сигнал."
    elif audio.jumps:
        action = "Сравните уровень до и после отмеченного перепада. Проверьте выравнивание громкости на стыке реплик."
    elif level_penalty:
        action = "Проверьте общий уровень на целевом устройстве и скорректируйте усиление с запасом до пика."
    return criterion(
        "sound",
        AUDIO,
        f"{summary}. Перепады — {len(audio.jumps)}, риск клиппинга — {clipping:.1f} с.",
        "Проверяются частые перепады, перегрузка и выход за широкий рабочий диапазон −28…−12 LUFS. Разборчивость и художественный баланс требуют прослушивания.",
        score=88 - level_penalty - jump_penalty - peak_penalty,
        confidence=84 if level is not None else 69,
        coverage=audio.duration / clip.length * (100 if level is not None else 75),
        action=action,
        times=[s.start for s in audio.clipping] + [j.time for j in audio.jumps] or [clip.start],
    )


def measured_events(scenes: Scenes | None, audio: Audio | None):
    if scenes:
        for change in scenes.changes:
            yield Event(
                code="change",
                category="change",
                start=change.time,
                title="Резкое изменение кадра" if change.abrupt else "Визуальное изменение",
                observation=f"Среднее отличие {change.delta:g} из 255. Возможны движение, свет или смена сцены.",
                source=scenes.method,
                certainty="high",
            )
        for span in scenes.static:
            yield Event(
                code="static",
                category="change",
                start=span.start,
                end=span.end,
                title="Почти статичный кадр",
                observation=f"Малое изменение изображения в течение {span.length:.1f} с.",
                source=scenes.method,
                certainty="high",
            )
        for zoom in scenes.zooms:
            yield Event(
                code="zoom",
                category="change",
                start=zoom.start,
                end=zoom.end,
                title="Возможная смена масштаба",
                observation=f"Коэффициент около {zoom.factor:g}. Причиной может быть движение объекта или камеры.",
                source=scenes.method,
                certainty="low",
            )
        if audio:
            for span in quiet_holds(scenes.static, audio.quiet):
                yield Event(
                    code="hold",
                    category="issue",
                    start=span.start,
                    end=span.end,
                    title="Тихий неподвижный участок",
                    observation=f"Статика совпадает с тихим звуком в течение {span.length:.1f} с.",
                    source=scenes.method + " · звук и изображение",
                    certainty="medium",
                    action="Проверьте, нужно ли всё это время зрителю, например для чтения схемы. Сравните с более короткой версией.",
                )
    if audio:
        for span in audio.quiet:
            yield Event(
                code="quiet",
                category="pause",
                start=span.start,
                end=span.end,
                title="Тихая дорожка",
                observation="Уровень RMS не выше −48 дБFS. Речевая пауза определяется отдельно.",
                source=AUDIO,
                certainty="high",
            )
        for span in audio.clipping:
            yield Event(
                code="clip",
                category="issue",
                start=span.start,
                end=span.end,
                title="Возможный клиппинг",
                observation="Обнаружены повторяющиеся отсчёты у предела или превышение 0 дБFS.",
                source=AUDIO,
                certainty="medium",
                action="Прослушайте пики в наушниках. Проверьте исходник до усиления, если слышно искажение.",
            )
        for jump in audio.jumps:
            yield Event(
                code="jump",
                category="issue",
                start=jump.time,
                title="Перепад уровня",
                observation=f"Уровень активного звука изменился с {jump.from_db:g} до {jump.to_db:g} дБFS.",
                source=AUDIO,
                certainty="high",
                action="Сравните уровень до и после метки и проверьте локальную коррекцию усиления.",
            )

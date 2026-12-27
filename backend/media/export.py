"""Выгрузка только локального отчёта, без исходного видео, кадров, путей и данных Live."""

import csv
import html
import io
import re
from typing import Literal

from ..export_text import csv_field
from ..local.ollama import LocalError
from .library import Report
from .subtitles import clock, subtitles

Kind = Literal["json", "md", "csv", "txt", "srt"]
TYPES = {
    "json": "application/json",
    "md": "text/markdown",
    "csv": "text/csv",
    "txt": "text/plain",
    "srt": "application/x-subrip",
}
CONFIDENCE = {"low": "низкая", "medium": "средняя", "high": "высокая"}
CATEGORIES = {
    "pause": "Пауза или тишина",
    "issue": "Проверить",
    "idea": "Идея",
    "change": "Изменение",
}
PROFILES = {"eco": "экономичный", "balanced": "сбалансированный", "maximum": "максимальный"}
DEPTH = {"technical": "технический", "speech": "с речью", "full": "полный"}


def plain(value):
    return str(value) if value is not None else "—"


def escape(value):
    text = html.escape(" ".join(plain(value).split()), quote=False)
    return re.sub(r"([\\`*_{}\[\]()#|!~])", r"\\\1", text)


def stamp(item):
    return clock(item.start) + ("–" + clock(item.end) if item.end is not None else "")


def timeline(report):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_ALL)
    writer.writerow(
        [
            "Начало",
            "Конец",
            "Тип",
            "Метка",
            "Наблюдение",
            "Рекомендация",
            "Основание",
            "Уверенность",
        ]
    )
    for event in report.assessment.events:
        row = [
            clock(event.start),
            clock(event.end) if event.end is not None else "",
            CATEGORIES[event.category],
            event.title,
            event.observation,
            event.action or "",
            event.source,
            CONFIDENCE[event.certainty],
        ]
        writer.writerow(csv_field(s) for s in row)
    return buffer.getvalue().encode("utf-8-sig")


def markdown(report: Report):
    h = report.summary
    r = report.assessment.rating
    a = report.audio
    tr = report.transcript
    i = report.info
    state = "частичный" if h.status == "partial" else "завершён"
    lines = [
        f"# EditScout · {escape(h.filename)}",
        f"{h.created} · {state} · {stamp(h.clip)}",
        f"Профиль {PROFILES[h.options.profile]} · анализ {DEPTH[h.options.depth]} · {h.duration_ms / 1000:.2f} с · алгоритм {h.algorithm}",
    ]
    if h.note:
        lines.extend(["### Заметка владельца", escape(h.note)])
    lines.extend(escape(n) for n in report.notices)

    def section(label):
        lines.append("## " + label)

    section("1. Общая оценка")
    lines.append(
        f"**{r.overall} из 100**"
        if r.overall is not None
        else "**Недостаточно данных для общей оценки.**"
    )
    lines.extend([r.explanation, "Оценка — предварительная редакторская эвристика."])
    section("2. Уверенность и покрытие")
    confidence = f"{r.confidence}%" if r.confidence is not None else "неизвестна"
    lines.append(
        f"Уверенность {confidence}. Покрытие {r.coverage}%. Учтено {r.counted} из {len(r.criteria)} критериев."
    )
    weights = r.weights.model_dump()
    table = [
        "| Критерий | Оценка | Вес | Покрытие | Уверенность |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for c in r.criteria:
        score = (
            "Неприменимо"
            if c.applicable is False
            else "Неизвестно"
            if c.score is None
            else str(c.score)
        )
        table.append(
            f"| {c.name} | {score} | {weights[c.code]} | {c.coverage}% | {c.confidence}% |"
        )
    lines.append("\n".join(table))
    for c in r.criteria:
        times = " · ".join(clock(t) for t in c.times)
        lines.extend(
            [
                "### " + c.name,
                escape(c.observation) + " " + escape(c.explanation),
                escape(c.source) + (" · " + times if times else ""),
            ]
        )
    for label, codes in [
        ("3. Сильные стороны", r.strengths),
        ("4. Основные недостатки", r.weaknesses),
    ]:
        section(label)
        lines.extend(
            [f"- **{c.name}** · {escape(c.observation)}" for c in r.criteria if c.code in codes]
            or ["Нет достаточно подтверждённых выводов по заданным порогам."]
        )
    section("5. Визуальный анализ")
    if report.vision and report.vision.frames:
        lines.append(
            "Суждения относятся только к выбранным снимкам. Между ними содержание могло измениться."
        )
        for f in report.vision.frames:
            lines.append(f"### {clock(f.time)} · {escape(f.reason)}")
            for note in f.findings.values():
                text = (
                    f"- **{escape(note.label)}** · {escape(note.value)}. {escape(note.explanation)}"
                )
                if note.action:
                    text += " " + escape(note.action)
                lines.append(
                    text
                    + f" Источник — {escape(note.source)}, уверенность {CONFIDENCE[note.certainty]}."
                )
    else:
        lines.append("Наблюдений по отдельным изображениям нет.")
    section("6. Речь и звук")
    if a:
        lines.append(
            f"Громкость {plain(a.lufs)} LUFS, пик {plain(a.peak_db)} дБFS, RMS {plain(a.rms_db)} дБFS. Тихих участков — {len(a.quiet)}, скачков уровня — {len(a.jumps)}, участков возможной перегрузки — {len(a.clipping)}."
        )
    else:
        lines.append("Нет измерений звука.")
    if tr:
        lines.append(
            f"Faster-Whisper {escape(tr.engine)} · {escape(tr.model)} · {tr.device.upper()}. Язык {escape(tr.language)}, вероятность языка {plain(tr.language_probability)}, средняя вероятность слова {plain(tr.word_probability)}."
        )
    section("7. Рекомендации монтажёру")
    lines.extend(
        [
            f"- **{c.name}** · {escape(c.recommendation)}"
            + (" " + " · ".join(clock(t) for t in c.times) if c.times else "")
            for c in r.criteria
            if c.recommendation
        ]
        or ["Нет обоснованных общих рекомендаций."]
    )
    section("8. Таймкоды")
    for e in report.assessment.events:
        lines.append(
            f"- **{stamp(e)} · {escape(e.title)}**. {escape(e.observation)} "
            + (escape(e.action) + " " if e.action else "")
            + f"Источник — {escape(e.source)}, уверенность {CONFIDENCE[e.certainty]}."
        )
    if not report.assessment.events:
        lines.append("Нет меток.")
    section("9. Потенциальные Shorts и Reels")
    for s in report.assessment.shorts:
        lines.extend(
            [
                f"### {stamp(s)} · {escape(s.title)}",
                f"{s.duration:g} с. {escape(s.reason)}",
                f"Начало — «{escape(s.hook)}». Ключевая фраза — «{escape(s.summary)}».",
                escape(s.visual),
                escape(s.context),
                "> " + escape(s.quote),
            ]
        )
    if not report.assessment.shorts:
        lines.append("В заданном диапазоне подходящих законченных фрагментов не найдено.")
    section("10. Расшифровка")
    if tr and tr.segments:
        lines.extend(f"{stamp(s)} · {escape(s.text)}" for s in tr.segments)
    else:
        lines.append("Расшифровка недоступна.")
    section("11. Технические метаданные")
    lines.extend(
        [
            f"{i.container} · {i.size} байт · {clock(i.duration)} · {i.width} × {i.height} · {i.aspect} · {plain(i.fps)} кадр/с",
            f"Видео {escape(i.video_codec)}, звук {escape(i.audio_codec)}, каналов {plain(i.channels)}, частота {plain(i.sample_rate)} Гц.",
            f"Модель изображений {escape(h.models.vision_model)} · версия {escape(h.models.vision_digest)}.",
            f"Модель речи {escape(h.models.speech_id)}.",
        ]
    )
    if report.scenes:
        scenes = report.scenes
        lines.append(
            f"Выборка {scenes.fps:g} кадр/с. Изменений — {len(scenes.changes)}, среднее между границами {scenes.mean:g} с, медиана {scenes.median:g} с."
        )
    return "\n\n".join(lines) + "\n"


def render(report: Report, kind: Kind) -> bytes:
    if kind not in report.formats:
        raise LocalError("Формат недоступен для этого отчёта. Проверьте расшифровку и её метки.")
    if kind == "csv":
        return timeline(report)
    if kind == "json":
        return report.model_dump_json(indent=2).encode()
    if kind == "md":
        return markdown(report).encode()
    if kind == "srt":
        return subtitles(report.transcript, report.summary.clip).encode()
    return ("\n".join(s.text for s in report.transcript.segments) + "\n").encode()

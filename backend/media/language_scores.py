"""Осторожные оценки по структуре распознанной речи."""

from .audio import Audio
from .editorial import ADVICE, EMOTION, EXAMPLE, Sentence, tokens
from .evidence import Event
from .options import Span
from .probe import MediaInfo
from .rating import criterion
from .speech import Transcript

SOURCE = "Faster-Whisper · локальная расшифровка"


def speech_scores(
    info: MediaInfo,
    clip: Span,
    audio: Audio | None,
    transcript: Transcript | None,
    lines: list[Sentence],
    events: list[Event],
):
    absent = not info.audio
    if not lines or not transcript:
        for key in ("pauses", "opening", "structure"):
            yield criterion(
                key,
                SOURCE,
                "Аудиодорожка отсутствует." if absent else "Нет пригодной расшифровки.",
                "Речевая часть критерия не применяется."
                if absent
                else "Нужен фрагмент с уверенно распознанной речью.",
                excluded=absent or key == "opening" and clip.start > 0,
            )
        return
    count = sum(len(tokens(line.text)) for line in lines)
    words = sum(len(s.words) for s in transcript.segments)
    word_quality = transcript.word_probability if transcript.word_probability is not None else 0.55
    certainty = word_quality * (0.7 if transcript.partial else 1.0)
    complete = sum(s.complete for s in lines)
    pauses = [e for e in events if e.code == "speech_pause"]
    topics = {e.start for e in events if e.code == "topic"}
    inside = [e for e in pauses if e.certainty == "medium" and e.end not in topics]
    excess = sum(max(0, e.end - e.start - 2.5) for e in inside)
    if not audio or words < 10 or count < 12 or clip.length < 10 or word_quality < 0.5:
        yield criterion(
            "pauses",
            SOURCE,
            f"Метки слов — {words}. Промежутков от 1,8 с — {len(pauses)}.",
            "Нужны звуковые измерения и достаточное число уверенных меток слов.",
        )
    else:
        yield criterion(
            "pauses",
            "Faster-Whisper + FFmpeg",
            f"Промежутков в речи — {len(pauses)}. С тишиной вне вероятной смены темы — {len(inside)}.",
            "Учитывается только часть паузы сверх 2,5 с при совпадении с тихим звуком. Авторский ритм может оправдывать её.",
            score=82 - 240 * excess / clip.length,
            confidence=65 * certainty,
            coverage=90 * min(1, words / max(1, count)) * min(1, audio.duration / clip.length),
            action="Прослушайте паузы внутри темы и проверьте укороченную версию, сохранив логическое ударение."
            if excess
            else None,
            times=[e.start for e in inside],
        )
    first = lines[0]
    intro = next((e for e in events if e.code == "intro"), None)
    if (
        clip.start > 0
        or clip.length < 10
        or count < 10
        or not first.complete
        or first.confidence < 0.5
    ):
        yield criterion(
            "opening",
            SOURCE,
            "Начало исходника вне отрезка." if clip.start > 0 else "Недостаточно речи в начале.",
            "Для разбора вступления нужен сам старт выпуска и завершённая распознанная фраза.",
            excluded=clip.start > 0,
        )
    else:
        hook = bool(
            first.question
            or ADVICE.search(first.text)
            or EXAMPLE.search(first.text)
            or EMOTION.search(first.text)
        )
        delayed = first.start >= 6
        action = (
            "Сравните начало с вариантом, в котором вопрос или тезис звучит перед длинным приветствием."
            if intro
            else (
                "Проверьте первые секунды до реплики. Если это техническое ожидание, сравните с началом от первого слова."
                if delayed
                else None
            )
        )
        yield criterion(
            "opening",
            SOURCE,
            f"Первая реплика с {first.start:g} с. "
            + (
                "Есть вопрос, пример, эмоция или совет."
                if hook
                else "Явный речевой акцент не распознан."
            ),
            "Проверяется только речевое начало. Удержание аудитории и смысл заставки не измеряются.",
            score=60 + 18 * hook + 6 * (first.end <= 8) - 12 * delayed - 16 * bool(intro),
            coverage=75,
            confidence=57 * certainty,
            action=action,
            times=[0, first.start],
        )
    if count < 25 or len(lines) < 3 or word_quality < 0.5:
        yield criterion(
            "structure",
            SOURCE,
            f"Распознано фраз — {len(lines)}, слов — {count}.",
            "Нужно не менее трёх фраз и 25 слов с пригодной уверенностью.",
        )
    else:
        echoes = [e for e in events if e.code in ("idea_repeat", "restart")]
        yield criterion(
            "structure",
            SOURCE,
            f"Завершены по пунктуации {complete} из {len(lines)} фраз. Повторов тезиса или начала — {len(echoes)}.",
            "Ориентир по границам предложений и повторению ключевых слов. Логику аргументации и факты нужно проверить вручную.",
            score=42 + 40 * complete / len(lines) - min(35, 100 * len(echoes) / len(lines)),
            coverage=min(85, count * 2),
            confidence=52 * certainty,
            action="Сравните повторные формулировки. Сохраните возражения, уточнения и важные примеры."
            if echoes
            else None,
            times=[e.start for e in echoes] or [line.start for line in lines if line.boundary],
        )

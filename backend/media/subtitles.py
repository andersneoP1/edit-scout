"""SRT только по существующим упорядоченным меткам. Таймкоды исходного видео."""

import textwrap

from ..local.ollama import LocalError
from .editorial import FINAL, join, speech_units
from .options import Span
from .speech import Transcript


def clock(seconds: float, divider="."):
    full, ms = divmod(round(seconds * 1000), 1000)
    minutes, s = divmod(full, 60)
    h, m = divmod(minutes, 60)
    return f"{h:02}:{m:02}:{s:02}{divider}{ms:03}"


def available(tr: Transcript | None, clip: Span):
    formats = ["json", "md", "csv"]
    if not tr or not tr.segments:
        return formats
    formats.append("txt")
    latest = clip.start
    if tr.partial:
        return formats
    for s in tr.segments:
        if s.start < latest or s.end > clip.end or round(s.start * 1000) >= round(s.end * 1000):
            return formats
        latest = s.end
    return [*formats, "srt"]


def cues(transcript: Transcript):
    batch = []
    for unit in speech_units(transcript):
        if (
            batch
            and not unit.attached
            and (
                unit.start - batch[-1].end > 0.65
                or unit.end - batch[0].start > 6
                or len(join(batch)) + 1 + len(unit.text) > 78
                or FINAL.search(batch[-1].text)
            )
        ):
            yield batch[0].start, batch[-1].end, join(batch)
            batch = []
        batch.append(unit)
    if batch:
        yield batch[0].start, batch[-1].end, join(batch)


def subtitles(transcript: Transcript, clip: Span):
    if "srt" not in available(transcript, clip):
        raise LocalError("Нет проверенных непересекающихся меток для SRT.")
    lines = []
    for i, (start, end, text) in enumerate(cues(transcript), 1):
        text = (
            " ".join(text.split())
            .replace("<", "‹")
            .replace(">", "›")
            .replace("{", "(")
            .replace("}", ")")
        )
        timing = clock(start, ",") + " --> " + clock(end, ",")
        lines.extend(
            [
                str(i),
                timing,
                textwrap.fill(text, 42, break_long_words=False, break_on_hyphens=False),
                "",
            ]
        )
    return "\n".join(lines) + "\n"

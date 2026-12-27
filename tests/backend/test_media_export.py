import csv
import io
import json
import re

import pytest

from backend.export_text import csv_field
from backend.local.ollama import LocalError
from backend.media import service
from backend.media.evidence import Event
from backend.media.export import render
from backend.media.options import Span
from backend.media.speech import Segment, Word, summarize
from backend.media.subtitles import available, clock, subtitles

from .test_media_api import analyze, media, upload  # noqa: F401
from .test_ollama import client


def transcript():
    return summarize(
        [
            Segment(
                start=4.5,
                end=12.001,
                text="Первая часть. Новая фраза.",
                language="ru",
                language_probability=0.98,
                avg_logprob=-0.01,
                no_speech_probability=0.02,
                words=[
                    Word(start=t, end=e, text=w, probability=0.99)
                    for t, e, w in [
                        (4.5, 5, "Первая"),
                        (5, 5.5, "часть."),
                        (10, 10.9, "Новая"),
                        (11, 12.001, "фраза."),
                    ]
                ],
            ),
            Segment(
                start=13,
                end=17,
                text="<i>Продолжение.</i>",
                language="ru",
                language_probability=0.92,
                avg_logprob=-0.03,
                no_speech_probability=0.01,
                words=[],
            ),
        ],
        "small",
        "cpu",
    )


def test_srt_with_real_boundaries_and_no_disguised_markup():
    clip = Span(start=4.1, end=20)
    assert clock(3599.9996, ",") == "01:00:00,000"
    tr = transcript()
    result = subtitles(tr, clip)
    assert result.count("-->") == 3
    assert "00:00:04,500 --> 00:00:05,500" in result
    assert "00:00:10,000 --> 00:00:12,001" in result and "<i>" not in result
    tr.segments[-1].start = 12
    assert available(tr, clip) == ["json", "md", "csv", "txt"]
    with pytest.raises(LocalError):
        subtitles(tr, clip)
    assert "srt" not in available(transcript(), Span(start=5, end=20))
    assert "srt" not in available(transcript().model_copy(update={"partial": True}), clip)
    assert available(None, clip) == ["json", "md", "csv"]


@pytest.mark.usefixtures("media")
def test_report_exports_protect_file_names_text_and_csv(monkeypatch, workdir):
    with client(workdir / "x.db") as c:
        entry = upload(c)
        data = analyze(c, entry)
        key = data["summary"]["id"]
        route = "media/reports/" + key
        for kind in ("txt", "srt"):
            assert c.get(route + "/export/" + kind).status_code == 409
        assert c.get(route + "/export/mp4").status_code == 422
        assert c.patch(
            route, json={"revision": 1, "note": "![link](https://example.com/a)<script>"}
        ).is_success
        md = c.get(route + "/export/md").text
        assert "![" not in md and "<script>" not in md and "&lt;script&gt;" in md
        assert len(re.findall(r"^## \d+\. ", md, re.MULTILINE)) == 11
        assert "Неизвестно" in md and "Расшифровка недоступна" in md
        report = c.app.state.media.library.read(key)
        report.assessment.events[0] = Event(
            code="check",
            category="idea",
            start=1,
            title=" =1+1",
            observation='тест;с кавычкой "\nстрока',
            source="@команда",
            certainty="low",
        )
        table = list(
            csv.reader(io.StringIO(render(report, "csv").decode("utf-8-sig")), delimiter=";")
        )
        assert len(table[1]) == 8 and table[1][3].startswith("'") and table[1][6].startswith("'")
        assert csv_field(" \t＝1+1").startswith("'")
        assert csv_field("Обычный текст") == "Обычный текст"

        c.put("settings", json={"enabled": True})

        async def fake_transcription(*args):
            return transcript()

        monkeypatch.setattr(service, "speech_id", lambda _: "local")
        monkeypatch.setattr(service, "transcribe", fake_transcription)
        other = analyze(c, upload(c), depth="speech")
        path = "media/reports/" + other["summary"]["id"] + "/export/"
        for kind in ("json", "md", "csv", "txt", "srt"):
            response = c.get(path + kind)
            assert response.is_success and "attachment" in response.headers["content-disposition"]
            assert (
                "no-store" in response.headers["cache-control"] and ".runtime" not in response.text
            )
            assert entry["token"] not in response.text
            if kind == "json":
                assert json.loads(response.content) == other
            if kind == "srt":
                assert response.text.count("-->") == 3
            if kind == "txt":
                assert "Первая часть. Новая фраза." in response.text

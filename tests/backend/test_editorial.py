from types import SimpleNamespace

from backend.media.editorial import (
    Sentence,
    Unit,
    diction,
    gaps,
    semantic_events,
    sentences,
    speech_units,
)
from backend.media.options import AnalysisOptions, Span
from backend.media.shorts import shortlist
from backend.media.speech import Segment, Word, summarize


def test_word_alignment_and_sentence_boundaries_do_not_create_times():
    seg = Segment(
        start=15,
        end=22,
        text="Это вопрос? Есть ответ.",
        language="ru",
        language_probability=0.95,
        avg_logprob=-0.2,
        no_speech_probability=0.1,
        words=[
            Word(start=t, end=t + 1, text=w, probability=0.9)
            for t, w in [(15, "Это"), (16, "вопрос?"), (20, "Есть"), (21, "ответ.")]
        ],
    )
    units = speech_units(summarize([seg], "base", "cpu"))
    lines = sentences(units)
    assert [(s.start, s.end, s.text) for s in lines] == [
        (15, 17, "Это вопрос?"),
        (20, 22, "Есть ответ."),
    ]
    assert lines[0].question and not lines[1].question
    missing = seg.model_copy(update={"words": seg.words[:-1]})
    assert [u.text for u in speech_units(summarize([missing], "base", "cpu"))] == [seg.text]
    with_audio = list(gaps(units, SimpleNamespace(quiet=[Span(start=17.2, end=19.9)])))
    assert len(with_audio) == 1 and with_audio[0].certainty == "medium"
    assert next(gaps(units, None)).certainty == "low"
    assert not list(gaps([], SimpleNamespace(quiet=[Span(start=0, end=30)])))


def test_ambiguous_words_and_false_starts():
    units = [
        Unit(i * 0.3, i * 0.3 + 0.25, w, 0.95)
        for i, w in enumerate(
            [
                "Почему",
                "очередь",
                "стала",
                "короче",
                "после",
                "покупки?",
                "Ну,",
                "мы,",
                "мы",
                "решили",
                "мы",
                "решили",
                "спросить.",
            ]
        )
    ]
    notes = list(diction(units))
    assert [n.code for n in notes] == ["filler", "repeat", "restart"]
    assert "Ну," in notes[0].observation
    intro = [
        Sentence(0, 3, "Всем привет.", 0.95),
        Sentence(4, 18, "Меня зовут редактор.", 0.95),
        Sentence(21, 24, "Как научиться делать монтаж?", 0.95),
        Sentence(24, 29, "Проверьте качество записи звука перед съёмкой.", 0.98),
        Sentence(29, 34, "Перед съёмкой проверьте качество записи звука.", 0.95),
    ]
    codes = [e.code for e in semantic_events(intro, Span(start=0, end=36))]
    assert {"intro", "topic", "thought", "idea_repeat"} <= set(codes)


def test_extracts_only_supported_complete_quotes_in_window():
    a = Sentence(40, 45, "Почему велосипед стоит выбрать заранее?", 0.91)
    b = Sentence(45.1, 57, "Проверьте высоту рамы и удобство посадки перед первой поездкой.", 0.95)
    c = Sentence(57, 62, "Поэтому размер лучше подобрать в магазине.", 0.89)
    d = Sentence(66, 70, "Как правильно затянуть крепление?", 0.92)
    e = Sentence(
        70,
        88,
        "Прочитайте инструкцию производителя, например раздел про момент затяжки каждого болта.",
        0.91,
    )
    clip = Span(start=39, end=90)
    options = AnalysisOptions()
    shorts = shortlist([a, b, c, d, e], options, clip)
    assert [(s.start, s.end) for s in shorts] == [(40, 62), (66, 88)]
    assert shorts[0].quote == " ".join(s.text for s in [a, b, c])
    assert shorts[0].title == shorts[0].hook == a.text and shorts[0].summary == b.text
    assert shorts[0].duration == 22 and shorts[0].visual and shorts[0].context
    assert not shortlist([a, b, c, d, e], AnalysisOptions(short_min=25), clip)
    assert not shortlist([a, b, c], options, Span(start=42, end=61))
    assert not shortlist([a, b], options, clip)
    assert not shortlist([a], options, clip)
    assert not shortlist([], options, clip)


def test_rejects_cutoff_negation_overlap_and_duplicate_claim():
    intro = Sentence(0, 4, "Почему эту смесь стоит разбавлять?", 0.9)
    claim = Sentence(
        5,
        21,
        "Сначала проверьте количество добавленной воды в предыдущем примере перед замешиванием.",
        0.91,
    )
    caveat = Sentence(21.2, 31, "Но итоговые пропорции зависят от сорта муки.", 0.86)
    clip = Span(start=0, end=35)
    assert not shortlist([intro, claim, caveat], AnalysisOptions(short_max=24), clip)
    assert not shortlist(
        [intro, Sentence(5, 22, "Незавершённый ответ", 0.88)], AnalysisOptions(), clip
    )
    assert not shortlist([intro, Sentence(5, 22, claim.text, 0.15)], AnalysisOptions(), clip)
    take = shortlist(
        [
            intro,
            claim,
            caveat,
            Sentence(32, 36, intro.text, 0.91),
            Sentence(37, 53, claim.text, 0.91),
            Sentence(54, 64, caveat.text, 0.86),
        ],
        AnalysisOptions(),
        Span(start=0, end=70),
    )
    assert len(take) == 1 and caveat.text in take[0].quote

import json

from vfc.claims import parse_claims
from vfc.timestamps import span_bounds


def _word(text, start, end):
    return {"word": text, "start": start, "end": end}


ZH = {
    "text": "大家好。阿波罗11号在1969年登月。谢谢。",
    "words": [
        _word("大家", 0.0, 0.4),
        _word("好。", 0.4, 0.8),
        _word("阿波罗", 5.0, 5.5),
        _word("11", 5.5, 5.8),
        _word("号", 5.8, 6.0),
        _word("在", 6.0, 6.2),
        _word("1969", 6.2, 6.9),
        _word("年", 6.9, 7.1),
        _word("登月。", 7.1, 7.8),
        _word("谢谢。", 9.0, 9.5),
    ],
}


def _claims(transcript, span, **times):
    raw = json.dumps({"claims": [{"text": "A claim.", "transcript_span": span, **times}]})
    skipped = []
    return parse_claims(raw, transcript, skipped=skipped), skipped


def test_chinese_span_gets_times_from_the_words():
    claims, _ = _claims(ZH, "阿波罗11号在1969年登月", start=30.0, end=33.0)
    assert [(c.start, c.end) for c in claims] == [(5.0, 7.8)]


def test_chinese_span_without_model_times_is_kept():
    claims, skipped = _claims(ZH, "阿波罗11号在1969年登月。")
    assert [(c.start, c.end) for c in claims] == [(5.0, 7.8)]
    assert skipped == []


def test_japanese_span_starting_inside_a_word():
    words = [_word(" 月面", 1.0, 1.5), _word("着陸", 1.5, 2.0), _word("は", 2.0, 2.2)]
    assert span_bounds(words, "面着陸") == (1.0, 2.0)


def test_thai_span_and_nearest_repeat():
    words = [_word("ดวง", 1.0, 1.3), _word("จันทร์", 1.3, 1.8), _word("ดวง", 9.0, 9.3), _word("จันทร์", 9.3, 9.8)]
    assert span_bounds(words, "ดวงจันทร์", near=8.0) == (9.0, 9.8)


def test_english_span_is_still_matched_word_by_word():
    words = [_word("the", 0.0, 0.2), _word("moonlight", 0.2, 0.8)]
    assert span_bounds(words, "themoon") is None


def test_decimal_point_and_percent_still_tell_figures_apart():
    words = [
        _word("增长", 0.0, 1.0), _word("35亿", 1.0, 2.0),
        _word("增长", 9.0, 10.0), _word("3", 10.0, 10.3), _word(".", 10.3, 10.4), _word("5亿", 10.4, 11.0),
        _word("下降", 20.0, 21.0), _word("5", 21.0, 22.0),
        _word("下降", 30.0, 31.0), _word("５％", 31.0, 32.0),
    ]
    assert span_bounds(words, "增长3.5亿") == (9.0, 11.0)
    assert span_bounds(words, "增长35亿", near=10.0) == (0.0, 2.0)
    assert span_bounds(words, "下降5%") == (30.0, 32.0)

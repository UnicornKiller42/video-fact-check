"""A quote that cuts a number in half names another figure, so it is not
found: "阿波罗1" is not in "阿波罗11号", "1.5" is not in "31.5" and "Apollo 1"
is not in "Apollo 11". Such a claim is left out as quote_not_found, and
span_bounds does not time it at the longer figure."""

import json

import pytest

from vfc.claims import SKIP_QUOTE_NOT_FOUND, parse_claims
from vfc.timestamps import span_bounds, span_in_text


def _word(text, start, end):
    return {"word": text, "start": start, "end": end}


ZH = {
    "text": "阿波罗11号在1969年登月。气温40度。增长31.5亿。",
    "words": [
        _word("阿波罗", 5.0, 5.5),
        _word("11", 5.5, 5.8),
        _word("号", 5.8, 6.0),
        _word("在", 6.0, 6.2),
        _word("1969", 6.2, 6.9),
        _word("年", 6.9, 7.1),
        _word("登月。", 7.1, 7.8),
        _word("气温", 8.0, 8.4),
        _word("40", 8.4, 8.8),
        _word("度。", 8.8, 9.0),
        _word("增长", 10.0, 10.4),
        _word("31.5", 10.4, 11.0),
        _word("亿。", 11.0, 11.3),
    ],
}

EN = {
    "text": "Apollo 11 landed in 1969. The ship was 110 metres long.",
    "words": [
        _word(w, float(i), float(i) + 0.5)
        for i, w in enumerate(
            "Apollo 11 landed in 1969. The ship was 110 metres long.".split()
        )
    ],
}


def _claims(transcript, span):
    raw = json.dumps(
        {"claims": [{"text": "A claim.", "transcript_span": span, "start": 30.0, "end": 33.0}]}
    )
    skipped = []
    return parse_claims(raw, transcript, skipped=skipped), skipped


CUT_ZH = [
    "阿波罗1",  # the start of "11"
    "阿波罗 1",
    "波罗1",
    "1号在",  # the end of "11"
    "气温4",
    "0度",
    "1.5亿",  # the end of "31.5"
    "增长31.",
    "增长31",  # the start of "31.5", the decimal point dropped
    "增长3",
    "96",  # inside "1969"
]


@pytest.mark.parametrize("span", CUT_ZH)
def test_chinese_quote_that_cuts_a_number_is_left_out(span):
    assert not span_in_text(span, ZH["text"])
    assert span_bounds(ZH["words"], span) is None
    claims, skipped = _claims(ZH, span)
    assert claims == []
    assert skipped == [{"text": "A claim.", "reason": SKIP_QUOTE_NOT_FOUND}]


@pytest.mark.parametrize(
    "span, start",
    [
        ("阿波罗11号", 5.0),
        ("阿波罗 11 号", 5.0),
        ("11号在1969年", 5.5),
        ("气温40度", 8.0),
        ("增长31.5亿", 10.0),
        ("31.5亿", 10.4),
        ("1969年登月", 6.2),
    ],
)
def test_chinese_quote_of_whole_figures_is_kept_and_timed(span, start):
    assert span_in_text(span, ZH["text"])
    claims, skipped = _claims(ZH, span)
    assert skipped == []
    assert len(claims) == 1 and claims[0].start == start


def test_cut_and_whole_figure_in_one_transcript_times_the_whole_one():
    transcript = {
        "text": "阿波罗11号起飞。阿波罗1号失火。",
        "words": [
            _word("阿波罗", 0.0, 0.5),
            _word("11", 0.5, 0.8),
            _word("号", 0.8, 1.0),
            _word("起飞。", 1.0, 1.5),
            _word("阿波罗", 20.0, 20.5),
            _word("1", 20.5, 20.8),
            _word("号", 20.8, 21.0),
            _word("失火。", 21.0, 21.5),
        ],
    }
    assert span_bounds(transcript["words"], "阿波罗1号") == (20.0, 21.0)
    claims, skipped = _claims(transcript, "阿波罗1号")
    assert skipped == [] and claims[0].start == 20.0


@pytest.mark.parametrize(
    "span",
    [
        "Apollo 1",  # the start of "11"
        "Apollo 1 landed",
        "pollo 11",  # the end of a word
        "ship was 11",  # the start of "110"
        "10 metres",  # the end of "110"
        "in 196",
    ],
)
def test_english_quote_that_cuts_a_word_is_left_out(span):
    assert not span_in_text(span, EN["text"])
    assert span_bounds(EN["words"], span) is None
    claims, skipped = _claims(EN, span)
    assert claims == []
    assert skipped == [{"text": "A claim.", "reason": SKIP_QUOTE_NOT_FOUND}]


@pytest.mark.parametrize(
    "span, start",
    [
        ("Apollo 11 landed", 0.0),
        ("apollo 11 landed in 1969", 0.0),
        ("ship was 110 metres", 6.0),
        ("110 metres long", 8.0),
    ],
)
def test_english_quote_of_whole_words_is_kept_and_timed(span, start):
    claims, skipped = _claims(EN, span)
    assert skipped == []
    assert len(claims) == 1 and claims[0].start == start

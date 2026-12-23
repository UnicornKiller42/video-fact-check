"""A quote right after a percent sign or an em dash is still found letter
by letter, a figure glued to a Chinese word by a minus sign keeps it, and
a quote that ends or starts inside a letter with a vowel
sign is left out like any other cut word."""

import json

import pytest

from vfc.claims import SKIP_QUOTE_NOT_FOUND, parse_claims
from vfc.timestamps import span_bounds, span_in_text


def _words(pieces):
    return [
        {"word": w, "start": float(i), "end": i + 0.5} for i, w in enumerate(pieces)
    ]


@pytest.mark.parametrize(
    "text, span",
    [
        ("今年经济增长了5%，3年内翻了一倍", "3年内翻了一倍"),
        ("今年经济增长了5%，3年内翻了一倍", "增长了5%"),
        ("原因只有一个——3名宇航员都活着回来了", "3名宇航员都活着回来了"),
        ("原因只有一个——3名宇航员都活着回来了", "原因只有一个——3名宇航员"),
        ("原因只有一个―3名宇航员都活着回来了", "3名宇航员都活着"),
    ],
)
def test_quote_after_a_percent_sign_or_em_dash_is_found(text, span):
    assert span_in_text(span, text)


@pytest.mark.parametrize(
    "text, span",
    [
        ("今年经济增长了5%，3年内翻了一倍", "增长了5"),
        ("气温-40度", "气温40度"),
        ("气温-40度", "40度"),
        ("一共3—5亿", "35亿"),
        ("一共3—5亿", "一共35亿"),
    ],
)
def test_figures_next_to_those_marks_still_count(text, span):
    assert not span_in_text(span, text)


def test_figure_glued_to_a_chinese_word_by_a_minus_sign_is_found_whole():
    assert span_in_text("气温-40度", "今天气温-40度，很冷")
    assert span_in_text("气温 -40 度", "今天气温-40度，很冷")
    assert span_bounds(_words(["今天", "气温-40度，", "很冷"]), "气温-40度") == (1.0, 1.5)
    assert span_bounds(_words(["今天", "气温-40度，", "很冷"]), "40度") is None


def test_quote_after_an_em_dash_is_timed():
    words = _words(["原因", "只有", "一个", "——", "3", "名", "宇航员", "都", "活着"])
    assert span_bounds(words, "3名宇航员都活着") == (4.0, 8.5)
    words = _words(["增长了", "5%，", "3", "年内", "翻了", "一倍"])
    assert span_bounds(words, "3年内翻了一倍") == (2.0, 5.5)


@pytest.mark.parametrize(
    "span",
    ["जनसंख्या 140 कर", "जनसंख्या 140 करो", "रत की जनसंख्या"],
)
def test_quote_that_cuts_a_letter_with_a_vowel_sign_is_left_out(span):
    text = "भारत की जनसंख्या 140 करोड़ है।"
    assert not span_in_text(span, text)
    raw = json.dumps(
        {"claims": [{"text": "A claim.", "transcript_span": span, "start": 1.0, "end": 2.0}]}
    )
    skipped = []
    transcript = {"text": text, "words": _words(text.split())}
    assert parse_claims(raw, transcript, skipped=skipped) == []
    assert skipped[0]["reason"] == SKIP_QUOTE_NOT_FOUND


def test_whole_words_next_to_vowel_signs_are_kept():
    text = "भारत की जनसंख्या 140 करोड़ है।"
    assert span_in_text("की जनसंख्या 140 करोड़", text)
    assert span_in_text("जनसंख्या 140 करोड़ है", text)

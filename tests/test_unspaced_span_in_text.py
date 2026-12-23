"""A Chinese, Japanese or Thai quote is found in the transcript letter by
letter, as span_bounds times it, so a space, a dropped comma or a full-width
digit in the model's copy does not leave the claim out."""

import json

import pytest

from vfc.claims import parse_claims
from vfc.timestamps import span_in_text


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


def _claims(transcript, span):
    raw = json.dumps(
        {"claims": [{"text": "A claim.", "transcript_span": span, "start": 30.0, "end": 33.0}]}
    )
    skipped = []
    return parse_claims(raw, transcript, skipped=skipped), skipped


@pytest.mark.parametrize(
    "span",
    [
        "阿波罗 11 号在 1969 年登月",  # spaces around the figures
        "阿波罗11号，在1969年登月",  # a comma the transcript does not have
        "阿波罗１１号在1969年登月",  # full-width digits
        "好阿波罗11号",  # the "。" between two sentences left out
    ],
)
def test_chinese_span_copied_with_other_spacing_or_punctuation_is_kept(span):
    claims, skipped = _claims(ZH, span)
    assert skipped == []
    assert len(claims) == 1 and claims[0].start in (0.4, 5.0)


def test_text_without_timed_words_keeps_the_model_time():
    transcript = {"text": ZH["text"], "words": []}
    claims, skipped = _claims(transcript, "阿波罗 11 号在 1969 年登月")
    assert skipped == []
    assert [(c.start, c.end) for c in claims] == [(30.0, 33.0)]


@pytest.mark.parametrize(
    "span",
    [
        "阿波罗12号在1969年登月",  # another figure
        "阿波罗1.1号",  # a decimal point is not dropped
        "阿波罗11%号",  # nor a percent sign
    ],
)
def test_other_words_or_figures_are_still_left_out(span):
    claims, skipped = _claims(ZH, span)
    assert claims == []
    assert skipped == [{"text": "A claim.", "reason": "quote_not_found"}]


def test_english_is_still_compared_word_by_word():
    assert not span_in_text("themoon", "the moonlight")
    assert not span_in_text("moon light", "the moonlight")

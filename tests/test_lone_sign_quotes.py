"""A quote is not found when it drops (or adds) a sign, currency mark,
percent or per-mille sign that sits right next to a digit in a word standing
alone in the transcript: "40度" is not "-40度" and "增长5" is not "增长5%",
since each names another figure."""

import json

import pytest

from vfc.claims import SKIP_QUOTE_NOT_FOUND, parse_claims
from vfc.timestamps import span_bounds, span_in_text


def _words(text):
    return [
        {"word": w, "start": float(i), "end": i + 0.5} for i, w in enumerate(text.split())
    ]


def _claims(text, span):
    transcript = {"text": text, "words": _words(text)}
    raw = json.dumps(
        {"claims": [{"text": "A claim.", "transcript_span": span, "start": 1.0, "end": 2.0}]}
    )
    skipped = []
    return parse_claims(raw, transcript, skipped=skipped), skipped


@pytest.mark.parametrize(
    "text, span",
    [
        ("今天 -40度 很冷", "40度"),
        ("今天 -40度 很冷", "今天 40度"),
        ("今天 +40度 很冷", "40度"),
        ("今天 –40度 很冷", "40度"),
        ("经济 增长5% 了", "增长5"),
        ("经济 增长5‰ 了", "增长5"),
        ("It was -40°C outside.", "40°C"),
        ("It was -40°C outside.", "was 40°C"),
        ("The dive went -5km down.", "5km down"),
        ("The growth was 5%x today.", "5x today"),
        # The other way round: the quote adds a mark the transcript lacks.
        ("今天 40度 很冷", "-40度"),
        ("经济 增长5 了", "增长5%"),
        ("It was 40°C outside.", "-40°C"),
    ],
)
def test_quote_with_another_figure_is_left_out(text, span):
    assert not span_in_text(span, text)
    assert span_bounds(_words(text), span) is None
    claims, skipped = _claims(text, span)
    assert claims == []
    assert [entry["reason"] for entry in skipped] == [SKIP_QUOTE_NOT_FOUND]


@pytest.mark.parametrize(
    "text, span",
    [
        ("今天 -40度 很冷", "-40度"),
        ("今天 -40度 很冷", "今天 -40度"),
        ("经济 增长5% 了", "增长5%"),
        ("It was -40°C outside.", "-40°C"),
        ("It was -40°C outside.", "It was"),
        ("It cost $5 today.", "cost $5"),
        ("It cost 1,000 dollars.", "cost 1000"),
        ("It cost 1000 dollars.", "cost 1,000"),
        ("Growth was (5%) today.", "5%"),
    ],
)
def test_quote_with_the_same_figure_is_kept(text, span):
    assert span_in_text(span, text)
    assert span_bounds(_words(text), span) is not None
    claims, skipped = _claims(text, span)
    assert skipped == [] and len(claims) == 1


def test_letter_by_letter_match_does_not_drop_a_plus_or_degree_sign():
    assert not span_in_text("气温40度", "今天气温+40度很冷")
    assert not span_in_text("气温40", "今天气温40°很冷")
    assert span_in_text("气温+40度", "今天气温+40度很冷")

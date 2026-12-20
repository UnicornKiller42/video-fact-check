import json

import pytest

from vfc.claims import parse_claims
from vfc.timestamps import span_bounds, span_in_text

TEXT = "In 1969, NASA landed twelve astronauts on the Moon. It didn’t cost much."
TRANSCRIPT = {
    "text": TEXT,
    "words": [
        {"word": word, "start": float(i), "end": i + 0.5}
        for i, word in enumerate(TEXT.split())
    ],
}


def _parse(span, start=0, end=1):
    raw = json.dumps(
        {"claims": [{"text": "A checkable claim.", "transcript_span": span, "start": start, "end": end}]}
    )
    return parse_claims(raw, TRANSCRIPT)


@pytest.mark.parametrize(
    "span, bounds",
    [
        ("nasa landed twelve astronauts on the moon", (2.0, 8.5)),
        ("In 1969 NASA landed", (0.0, 3.5)),
        ("It didn't cost much", (9.0, 12.5)),
        ("the Moon it didn’t", (7.0, 10.5)),
    ],
)
def test_span_with_other_case_or_punctuation_keeps_claim_and_times(span, bounds):
    claims = _parse(span, start=40, end=41)
    assert len(claims) == 1
    assert (claims[0].start, claims[0].end) == bounds
    assert claims[0].transcript_span == span


def test_span_with_other_words_is_still_dropped():
    assert _parse("NASA landed eleven astronauts") == []
    assert _parse("landed twelve on the Moon") == []


def test_span_in_text_matches_whole_words_only():
    assert span_in_text("NASA landed", TEXT)
    assert not span_in_text("ASA landed", TEXT)
    assert not span_in_text("", TEXT)


def test_span_bounds_treats_curly_and_straight_apostrophes_alike():
    words = TRANSCRIPT["words"]
    assert span_bounds(words, "didn't cost") == (10.0, 11.5)


def test_sign_currency_and_percent_stay_part_of_a_figure():
    text = "It fell to -5 degrees and cost $5 or 5% more, said 7."
    assert span_in_text("fell to -5 degrees", text)
    assert span_in_text("cost $5 or 5% more", text)
    assert span_in_text("more said 7", text)
    assert not span_in_text("fell to 5 degrees", text)
    assert not span_in_text("cost 5 or", text)
    assert not span_in_text("or 5 more", text)

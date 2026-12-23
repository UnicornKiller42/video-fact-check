"""A quote of whole words is kept when the transcript glues the next word on
with punctuation and no space ("so...we", "landed--on", "U.S.-led",
"NASA's"), while a quote that cuts a word or a figure there is still left
out as quote_not_found."""

import json

import pytest

from vfc.claims import SKIP_QUOTE_NOT_FOUND, parse_claims
from vfc.timestamps import span_in_text


def _claims(text, span):
    transcript = {
        "text": text,
        "words": [
            {"word": w, "start": float(i), "end": i + 0.5}
            for i, w in enumerate(text.split())
        ],
    }
    raw = json.dumps(
        {"claims": [{"text": "A claim.", "transcript_span": span, "start": 1.0, "end": 2.0}]}
    )
    skipped = []
    return parse_claims(raw, transcript, skipped=skipped), skipped


@pytest.mark.parametrize(
    "text, span",
    [
        ("And so...we left the base.", "And so"),
        ("We landed--on the Moon in 1969.", "We landed"),
        ("The U.S.-led coalition won.", "The U.S."),
        ("Most funding for NASA's moon program ended.", "funding for NASA"),
        ("Most funding for NASA's moon program ended.", "Funding for nasa"),
    ],
)
def test_whole_words_before_glued_punctuation_are_kept(text, span):
    assert span_in_text(span, text)
    claims, skipped = _claims(text, span)
    assert skipped == [] and len(claims) == 1


@pytest.mark.parametrize(
    "text, span",
    [
        ("It grew 1.5--maybe 2 times.", "It grew 1"),
        ("It grew 1.5--maybe 2 times.", "grew 1."),
        ("It grew 1.5--maybe 2 times.", ".5--maybe"),
        ("It cost 1,000...or so.", "It cost 1"),
        ("Growth of 5%...at best.", "Growth of 5"),
        ("It was -40 degrees--cold.", "40 degrees"),
        ("Apollo 11--the first landing.", "Apollo 1"),
        ("The ship was 110--long.", "10--long"),
        ("Temperatures of 40°C...today.", "Temperatures of 40"),
    ],
)
def test_quote_that_cuts_a_glued_figure_is_left_out(text, span):
    assert not span_in_text(span, text)
    claims, skipped = _claims(text, span)
    assert claims == []
    assert skipped == [{"text": "A claim.", "reason": SKIP_QUOTE_NOT_FOUND}]

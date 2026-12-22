"""A dash or "..." on its own is not a word when a quote is timed.

Whisper's text has "—", "-" and "..." between words, but its timed words
leave them out (or give an empty word). The model copies the quote from the
text, so "cost — adjusted for inflation — about" never matched the timed
words, and the claim got the model's own guess of its time, or none. In a
long video, timed from marks 30 seconds apart, the guess can be far off.
"""

import json

import pytest

from vfc.claims import parse_claims
from vfc.timestamps import span_bounds

TEXT = "In 3700 seconds. The program cost — adjusted for inflation — about 280 billion dollars ... Then more."
WORDS = [
    {"word": word, "start": 3700.0 + i, "end": 3700.5 + i}
    for i, word in enumerate(
        "In 3700 seconds. The program cost adjusted for inflation about 280 billion dollars Then more.".split()
    )
]


@pytest.mark.parametrize(
    "span, bounds",
    [
        ("cost — adjusted for inflation — about 280 billion", (3705.0, 3711.5)),
        ("280 billion dollars ... Then more", (3710.0, 3714.5)),
        ("program cost - adjusted", (3704.0, 3706.5)),
    ],
)
def test_quote_with_lone_dash_or_dots_gets_word_times(span, bounds):
    raw = json.dumps(
        {"claims": [{"text": "The program cost 280 billion dollars.", "transcript_span": span,
                     "start": "1:00:00", "end": "1:00:05"}]}
    )
    claims = parse_claims(raw, {"text": TEXT, "words": WORDS})
    assert [(c.start, c.end) for c in claims] == [bounds]


def test_empty_timed_word_does_not_break_a_quote():
    words = [
        {"word": "Apollo", "start": 1.0, "end": 1.5},
        {"word": "", "start": 1.5, "end": 1.5},
        {"word": "landed", "start": 2.0, "end": 2.5},
    ]
    assert span_bounds(words, "Apollo landed") == (1.0, 2.5)


def test_timed_dash_word_is_skipped_too():
    words = [
        {"word": "Apollo", "start": 1.0, "end": 1.5},
        {"word": "—", "start": 1.5, "end": 1.6},
        {"word": "landed", "start": 2.0, "end": 2.5},
    ]
    assert span_bounds(words, "Apollo landed") == (1.0, 2.5)
    assert span_bounds(words, "— Apollo —") == (1.0, 1.5)


def test_quote_of_only_dashes_is_not_placed():
    assert span_bounds(WORDS, "— ...") is None

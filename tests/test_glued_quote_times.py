"""A quote kept because the transcript glues the next word on ("NASA's",
"so...we") is timed by its words, not by the model's guess."""

import json

import pytest

from vfc.claims import parse_claims
from vfc.timestamps import span_bounds


def _words(text, step=10.0):
    return [
        {"word": w, "start": i * step, "end": i * step + 1.0}
        for i, w in enumerate(text.split())
    ]


@pytest.mark.parametrize(
    "text, span, bounds",
    [
        ("In 1969 the budget of NASA's moon program was huge.", "the budget of NASA", (20.0, 51.0)),
        ("Well and so...we left the base.", "and so", (10.0, 21.0)),
        ("We landed--on the Moon in 1969.", "We landed", (0.0, 11.0)),
        ("Most funding for NASA's moon program ended.", "Funding for nasa", (10.0, 31.0)),
    ],
)
def test_glued_quote_is_timed_by_its_words(text, span, bounds):
    assert span_bounds(_words(text), span) == bounds
    transcript = {"text": text, "words": _words(text)}
    raw = json.dumps(
        {"claims": [{"text": "A claim.", "transcript_span": span, "start": 0.0, "end": 1.0}]}
    )
    assert [(c.start, c.end) for c in parse_claims(raw, transcript)] == [bounds]


def test_glued_quote_said_twice_is_timed_near_the_model_guess():
    text = "NASA's budget grew. Later NASA's budget fell."
    assert span_bounds(_words(text), "NASA", near=45.0) == (40.0, 41.0)
    assert span_bounds(_words(text), "NASA", near=None) == (0.0, 1.0)


@pytest.mark.parametrize(
    "text, span",
    [("Apollo 11--the first landing.", "Apollo 1"), ("It grew 1.5--maybe 2 times.", "It grew 1")],
)
def test_glued_quote_that_cuts_a_figure_is_not_timed(text, span):
    assert span_bounds(_words(text), span) is None

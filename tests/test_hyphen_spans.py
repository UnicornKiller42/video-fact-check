"""Quotes with a hyphenated word are timed from Whisper's split words.

Whisper times "well-known" as two words, "well" and "known" (or "well-"
and "known"), so a quote holding "well-known" never equalled a run of them.
"""

import json

from vfc.claims import parse_claims
from vfc.timestamps import span_bounds, span_in_text

TEXT = "It is a well-known fact that the 1990-1995 data came from a long-term study."


def _words(pieces):
    return [{"word": word, "start": float(i), "end": i + 0.5} for i, word in enumerate(pieces)]


API_WORDS = _words(
    ["It", "is", "a", "well", "known", "fact", "that", "the", "1990", "1995",
     "data", "came", "from", "a", "long", "term", "study"]
)
LOCAL_WORDS = _words(
    ["It", "is", "a", "well-", "known", "fact", "that", "the", "1990-1995",
     "data", "came", "from", "a", "long-", "term", "study."]
)


def test_hyphenated_quote_is_timed_from_split_api_words():
    assert span_bounds(API_WORDS, "a well-known fact") == (2.0, 5.5)
    assert span_bounds(API_WORDS, "the 1990-1995 data") == (7.0, 10.5)
    assert span_bounds(API_WORDS, "a long-term study.") == (13.0, 16.5)


def test_hyphenated_quote_is_timed_from_local_words_with_trailing_hyphen():
    assert span_bounds(LOCAL_WORDS, "a well-known fact") == (2.0, 5.5)
    assert span_bounds(LOCAL_WORDS, "a long-term study") == (12.0, 15.5)


def test_quote_without_its_hyphen_still_matches():
    assert span_in_text("a well known fact", TEXT)
    assert span_bounds(API_WORDS, "a well known fact") == (2.0, 5.5)


def test_negative_figures_keep_their_sign():
    words = _words(["it", "fell", "to", "-5", "degrees"])
    assert span_bounds(words, "fell to 5 degrees") is None
    assert span_bounds(words, "fell to -5 degrees") == (1.0, 4.5)


def test_claim_with_hyphenated_quote_gets_the_word_times_not_no_time():
    raw = json.dumps({"claims": [{"text": "The fact is well known.", "transcript_span": "a well-known fact"}]})
    skipped = []
    claims = parse_claims(raw, {"text": TEXT, "words": API_WORDS}, skipped=skipped)
    assert skipped == []
    assert [(c.start, c.end) for c in claims] == [(2.0, 5.5)]

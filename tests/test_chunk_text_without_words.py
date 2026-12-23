"""A chunk whose reply has text but no timed words must not cost its
neighbour the overlap's words, nor write the overlap's text twice."""

from vfc.claims import parse_claims
from vfc.transcribe import _merge_chunks


def _word(text, start):
    return {"word": text, "start": start, "end": start + 0.3}


def test_words_past_the_cut_are_kept_when_the_next_chunk_has_no_words():
    results = [
        (
            "Thanks for watching, see you soon.",
            [
                _word("Thanks", 599.0),
                _word("for", 599.4),
                _word("watching,", 599.8),
                _word("see", 600.5),
                _word("you", 601.2),
                _word("soon.", 601.5),
            ],
        ),
        ("see you soon. Bye now.", []),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "Thanks for watching, see you soon. Bye now."
    assert [word["word"] for word in merged["words"]][-3:] == ["see", "you", "soon."]
    raw = '{"claims": [{"text": "See you soon", "transcript_span": "see you soon", "start": 600, "end": 602, "kind": "fact"}]}'
    skipped = []
    claims = parse_claims(raw, merged, skipped=skipped)
    assert skipped == []
    assert (claims[0].start, claims[0].end) == (600.5, 601.8)


def test_words_before_the_cut_are_kept_when_the_earlier_chunk_has_no_words():
    results = [
        ("one two three four", []),
        (
            "three four five",
            [_word("three", 600.3), _word("four", 601.4), _word("five", 603.0)],
        ),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "one two three four five"
    assert [word["word"] for word in merged["words"]] == ["three", "four", "five"]


def test_a_chunk_that_heard_nothing_is_still_left_out():
    results = [
        ("one two", [_word("one", 600.2), _word("two", 601.4)]),
        ("", []),
        ("three", [_word("three", 1300.0)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "one two three"
    assert [word["word"] for word in merged["words"]] == ["one", "two", "three"]

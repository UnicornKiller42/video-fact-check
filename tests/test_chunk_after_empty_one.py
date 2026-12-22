"""A chunk that heard nothing must not cost the earlier chunk its overlap."""

from vfc.claims import parse_claims
from vfc.transcribe import _merge_chunks


def _word(text, start):
    return {"word": text, "start": start, "end": start + 0.3}


def _results():
    # Speech ends 1.5 s into the overlap; the short last chunk, two and a
    # half seconds of trailing audio, comes back from Whisper empty.
    return [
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
        ("", []),
    ]


def test_words_past_the_cut_are_kept_when_the_next_chunk_is_empty():
    merged = _merge_chunks(_results())
    assert merged["text"] == "Thanks for watching, see you soon."
    assert [word["word"] for word in merged["words"]][-2:] == ["you", "soon."]


def test_a_quote_ending_in_the_overlap_is_still_found():
    merged = _merge_chunks(_results())
    raw = '{"claims": [{"text": "See you soon", "transcript_span": "see you soon", "start": 600, "end": 602, "kind": "fact"}]}'
    skipped = []
    claims = parse_claims(raw, merged, skipped=skipped)
    assert skipped == []
    assert (claims[0].start, claims[0].end) == (600.5, 601.8)


def test_an_empty_chunk_in_the_middle_keeps_the_earlier_overlap():
    results = [
        ("one two", [_word("one", 600.2), _word("two", 601.4)]),
        ("", []),
        ("three", [_word("three", 1300.0)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "one two three"
    assert [word["word"] for word in merged["words"]] == ["one", "two", "three"]

"""Review of patch 18: the later chunk must not pick up after another
instance of a common word that happens to sit near the seam."""

from vfc.transcribe import _merge_chunks


def _word(text, start):
    return {"word": text, "start": start, "end": start + 0.2}


def _texts(merged):
    return [word["word"] for word in merged["words"]]


def test_repeated_word_at_the_seam_is_matched_to_the_right_copy():
    # "the the" right before the cut at 601.0; the later chunk times every
    # word 0.3 s later, so its first "the" sits exactly on the earlier
    # chunk's last kept word.
    results = [
        ("we saw the the cat", [_word("we", 599.9), _word("saw", 600.2), _word("the", 600.6), _word("the", 600.9), _word("cat", 601.3)]),
        ("we saw the the cat sat", [_word("we", 600.2), _word("saw", 600.5), _word("the", 600.9), _word("the", 601.2), _word("cat", 601.6), _word("sat", 602.0)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "we saw the the cat sat"
    assert _texts(merged) == ["we", "saw", "the", "the", "cat", "sat"]


def test_an_earlier_instance_is_not_taken_for_a_missing_copy():
    # The later chunk heard the last kept "the" as "a"; its "the" 0.45 s
    # earlier is a different word and must not be matched.
    results = [
        ("on the cat the", [_word("on", 600.1), _word("the", 600.45), _word("cat", 600.6), _word("the", 600.9), _word("mat", 601.2)]),
        ("on the cat a mat now", [_word("on", 600.1), _word("the", 600.45), _word("cat", 600.6), _word("a", 600.9), _word("mat", 601.2), _word("now", 601.6)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "on the cat the mat now"
    assert _texts(merged) == ["on", "the", "cat", "the", "mat", "now"]
    starts = [word["start"] for word in merged["words"]]
    assert starts == sorted(starts)


def test_overlap_is_kept_when_the_earlier_chunk_heard_nothing():
    results = [
        ("", []),
        ("hello there", [_word("hello", 600.5), _word("there", 601.5)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "hello there"
    assert _texts(merged) == ["hello", "there"]

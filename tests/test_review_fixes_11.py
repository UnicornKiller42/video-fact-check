"""Review of patch 19: picking the later chunk's copy of the last kept word
when the seam words sit in the first half second of the later chunk."""

from vfc.transcribe import _merge_chunks


def _word(text, start):
    return {"word": text, "start": start, "end": start + 0.2}


def _texts(merged):
    return [word["word"] for word in merged["words"]]


def test_repeated_word_early_in_the_overlap_is_matched_to_the_right_copy():
    # "the the" at 600.1 and 600.4; the later chunk clips "saw" and times
    # every word 0.3 s later, so its first "the" sits exactly on the last
    # kept one. The copy with more matching words before it must win.
    results = [
        ("we saw the the", [_word("we", 599.5), _word("saw", 599.8), _word("the", 600.1), _word("the", 600.4)]),
        ("aw the the cat", [_word("aw", 600.0), _word("the", 600.4), _word("the", 600.7), _word("cat", 601.1)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "we saw the the cat"
    assert _texts(merged) == ["we", "saw", "the", "the", "cat"]


def test_an_earlier_instance_is_not_taken_when_the_words_after_it_were_kept():
    # The later chunk heard the last kept "the" as "a". Its "the" at 600.1
    # is the first one, and "big" right after it was already kept.
    results = [
        ("of the big the mat", [_word("of", 599.8), _word("the", 600.1), _word("big", 600.3), _word("the", 600.6), _word("mat", 601.1)]),
        ("the big a mat now", [_word("the", 600.1), _word("big", 600.3), _word("a", 600.6), _word("mat", 601.1), _word("now", 601.5)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "of the big the mat now"
    assert _texts(merged) == ["of", "the", "big", "the", "mat", "now"]
    starts = [word["start"] for word in merged["words"]]
    assert starts == sorted(starts)

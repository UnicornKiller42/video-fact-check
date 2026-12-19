"""Review of the chunk seam (patch 17): words timed a little differently by
the two chunks, and a cut inside a hyphenated word."""

from vfc.transcribe import _merge_chunks


def _word(text, start):
    return {"word": text, "start": start, "end": start + 0.3}


def _texts(merged):
    return [word["word"] for word in merged["words"]]


def test_a_word_timed_on_both_sides_of_the_cut_is_written_once():
    # The cut is at 601.0: the first chunk puts "moon" just before it,
    # the second just after it.
    results = [
        ("we went to the moon today", [_word("we", 599.0), _word("went", 599.5), _word("to", 600.2), _word("the", 600.5), _word("moon", 600.98), _word("today", 601.5)]),
        ("to the moon today and back", [_word("to", 600.25), _word("the", 600.55), _word("moon", 601.03), _word("today", 601.5), _word("and", 602.1), _word("back", 602.5)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "we went to the moon today and back"
    assert _texts(merged) == ["we", "went", "to", "the", "moon", "today", "and", "back"]


def test_a_word_timed_after_the_cut_by_one_chunk_and_before_by_the_other_is_kept():
    results = [
        ("we went to the moon today", [_word("we", 599.0), _word("went", 599.5), _word("to", 600.2), _word("the", 600.5), _word("moon", 601.02), _word("today", 601.5)]),
        ("to the moon today and back", [_word("to", 600.25), _word("the", 600.55), _word("moon", 600.97), _word("today", 601.5), _word("and", 602.1), _word("back", 602.5)]),
    ]
    merged = _merge_chunks(results)
    assert merged["text"] == "we went to the moon today and back"
    assert _texts(merged) == ["we", "went", "to", "the", "moon", "today", "and", "back"]


def test_seam_inside_a_hyphenated_word_adds_no_space():
    results = [
        ("it is well-known", [_word("it", 598.0), _word("is", 598.5), _word("well", 600.4), _word("known", 601.3)]),
        ("well-known fact", [_word("well", 600.4), _word("known", 601.3), _word("fact", 602.0)]),
    ]
    assert _merge_chunks(results)["text"] == "it is well-known fact"


def test_chunks_that_disagree_on_the_hyphen_keep_a_space():
    results = [
        ("it is well known", [_word("it", 598.0), _word("is", 598.5), _word("well", 600.4), _word("known", 601.3)]),
        ("well-known fact", [_word("well", 600.4), _word("known", 601.3), _word("fact", 602.0)]),
    ]
    assert _merge_chunks(results)["text"] == "it is well known fact"

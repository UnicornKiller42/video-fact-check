import json

from vfc.claims import parse_claims


TRANSCRIPT = {
    "text": "Hello. The moon is far away. Mars is red. Bye.",
    "words": [
        {"word": "Hello.", "start": 0.0, "end": 0.5},
        {"word": "The", "start": 1.0, "end": 1.2},
        {"word": "moon", "start": 1.2, "end": 1.6},
        {"word": "is", "start": 1.6, "end": 1.8},
        {"word": "far", "start": 1.8, "end": 2.1},
        {"word": "away.", "start": 2.1, "end": 2.6},
        {"word": "Bye.", "start": 59.0, "end": 60.0},
    ],
}


def _times(span, start, end, transcript=TRANSCRIPT):
    raw = json.dumps({"claims": [{"text": "A claim.", "transcript_span": span, "start": start, "end": end}]})
    return [(c.start, c.end) for c in parse_claims(raw, transcript)]


def test_model_time_past_the_end_of_the_video_is_kept_inside_it():
    # "Mars is red" is in the text but not in the timed words, so the
    # model's own time is used.
    assert _times("Mars is red", 30.0, 5000.0) == [(30.0, 60.0)]
    assert _times("Mars is red", 4000.0, 5000.0) == [(60.0, 60.0)]


def test_model_end_before_start_is_raised_to_start():
    assert _times("Mars is red", 30.0, 10.0) == [(30.0, 30.0)]


def test_matched_words_and_claims_at_zero_are_unchanged():
    assert _times("Hello.", 0.0, 0.0) == [(0.0, 0.5)]
    no_ends = {"text": TRANSCRIPT["text"], "words": [{"word": "x", "start": 0.0}]}
    assert _times("Mars is red", 30.0, 5000.0, no_ends) == [(30.0, 5000.0)]

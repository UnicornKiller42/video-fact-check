import json

from vfc.claims import SKIP_NO_TIME, parse_claims

TRANSCRIPT = {"text": "Hello. Mars is red. Bye.", "words": []}


def _parse(start, end):
    raw = json.dumps({"claims": [{"text": "Mars is red.", "transcript_span": "Mars is red", "start": start, "end": end}]})
    skipped: list[dict] = []
    claims = parse_claims(raw, TRANSCRIPT, skipped=skipped)
    return [(c.start, c.end) for c in claims], skipped


def test_huge_model_time_without_timed_words_counts_as_no_time():
    # With no timed words there is no video end to keep a guess inside,
    # so 1e300 was kept and shown as a 300-digit timestamp and deep link.
    claims, skipped = _parse(1e300, 1e300)
    assert claims == []
    assert skipped == [{"text": "Mars is red.", "reason": SKIP_NO_TIME}]
    claims, skipped = _parse("1e300", "1e300")
    assert claims == []


def test_huge_model_end_is_cut_to_the_start():
    claims, _ = _parse(30.0, 1e300)
    assert claims == [(30.0, 30.0)]


def test_long_but_plausible_model_times_are_kept():
    claims, _ = _parse(10 * 3600.0, 10 * 3600.0 + 5)
    assert claims == [(36000.0, 36005.0)]

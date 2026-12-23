import json

import pytest

from vfc.claims import parse_claims, parse_time


@pytest.mark.parametrize(
    "value, seconds",
    [
        ("12,5", 12.5),
        ("0:01:02,5", 62.5),
        ("00:01:02,500", 62.5),
        ("1m30s", 90.0),
        ("1h2m3s", 3723.0),
        ("90s", 90.0),
        ("1h", 3600.0),
        ("2 min 5 sec", 125.0),
        ("1M30S", 90.0),
        ("1m2.5s", 62.5),
    ],
)
def test_decimal_comma_and_unit_forms_are_read(value, seconds):
    assert parse_time(value) == seconds


@pytest.mark.parametrize(
    "value, seconds",
    [("12.5", 12.5), ("0:05", 5.0), ("1:02:03.5", 3723.5), (7, 7.0), ("8", 8.0)],
)
def test_existing_forms_are_unchanged(value, seconds):
    assert parse_time(value) == seconds


@pytest.mark.parametrize(
    "value", ["", "h", "m30", "1,2,3", "1.5,2", "-5s", "5 apples", "s"]
)
def test_other_text_is_still_unreadable(value):
    assert parse_time(value) is None


def test_claim_without_word_timing_keeps_a_unit_time():
    # "Mars is red" is in the text but not in the timed words, so the
    # model's own time is all there is; it used to be dropped as no_time.
    transcript = {
        "text": "Hello. Mars is red. Bye.",
        "words": [
            {"word": "Hello.", "start": 0.0, "end": 0.5},
            {"word": "Bye.", "start": 199.0, "end": 200.0},
        ],
    }
    raw = json.dumps({"claims": [
        {"text": "Mars is red.", "transcript_span": "Mars is red", "start": "1m30s", "end": "1m32,5s"},
    ]})
    skipped = []
    claims = parse_claims(raw, transcript, skipped=skipped)
    assert [(c.start, c.end) for c in claims] == [(90.0, 92.5)]
    assert skipped == []


@pytest.mark.parametrize("value", ["1:-30", "-1:90", "1:00:-5"])
def test_clock_time_with_a_negative_part_is_unreadable(value):
    # Summed, "1:-30" would read as 30 s and "-1:90" as 30 s too.
    assert parse_time(value) is None


@pytest.mark.parametrize("value", ["1:75", "1:61", "1:99:00", "0:60.5", "1:60,5"])
def test_clock_time_with_a_part_of_60_or_more_is_unreadable(value):
    # Summed, "1:75" read as 135 s; minutes and seconds run to 59.
    assert parse_time(value) is None


@pytest.mark.parametrize(
    "value, seconds",
    [("1:59.9", 119.9), ("75:00", 4500.0), ("1:02:03", 3723.0), ("0:59.5", 59.5)],
)
def test_clock_time_with_parts_below_60_still_reads(value, seconds):
    assert parse_time(value) == pytest.approx(seconds)


@pytest.mark.parametrize(
    "value, seconds",
    [
        ("0:60", 60.0),
        ("1:60.0", 120.0),
        ("0:60,0", 60.0),
        ("1:60:00", 7200.0),
        ("00:59.999", 59.999),
    ],
)
def test_clock_time_rounded_up_to_60_still_reads(value, seconds):
    # 59.96 s written with whole or tenth seconds is "0:60" or "0:60.0".
    assert parse_time(value) == pytest.approx(seconds)


def test_claim_with_a_rounded_up_clock_time_is_kept():
    transcript = {
        "text": "Hello. Mars is red. Bye.",
        "words": [
            {"word": "Hello.", "start": 0.0, "end": 0.5},
            {"word": "Bye.", "start": 199.0, "end": 200.0},
        ],
    }
    raw = json.dumps({"claims": [
        {"text": "Mars is red.", "transcript_span": "Mars is red", "start": "0:60", "end": "1:02"},
    ]})
    skipped = []
    claims = parse_claims(raw, transcript, skipped=skipped)
    assert [(claim.start, claim.end) for claim in claims] == [(60.0, 62.0)]
    assert skipped == []


def test_claim_with_only_a_malformed_clock_time_is_left_out():
    transcript = {
        "text": "Hello. Mars is red. Bye.",
        "words": [
            {"word": "Hello.", "start": 0.0, "end": 0.5},
            {"word": "Bye.", "start": 199.0, "end": 200.0},
        ],
    }
    raw = json.dumps({"claims": [
        {"text": "Mars is red.", "transcript_span": "Mars is red", "start": "1:75", "end": "1:80"},
    ]})
    skipped = []
    assert parse_claims(raw, transcript, skipped=skipped) == []
    assert skipped == [{"text": "Mars is red.", "reason": "no_time"}]

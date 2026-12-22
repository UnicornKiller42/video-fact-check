"""A time such as "-0:05" from the model is unreadable, like "-5" or "-1:30".

Its first part is "-0", which as a number is not below zero, so the minus
sign was lost and "-0:05" read as 5 seconds. A claim the timed words could
not place was then shown at 0:05 instead of being listed as having no time.
"""

import json

import pytest

from vfc.claims import SKIP_NO_TIME, parse_claims, parse_time


@pytest.mark.parametrize("value", ["-0:05", "-0:00:05", " -0:30", "-0", "-0.0"])
def test_time_with_a_minus_sign_is_unreadable(value):
    assert parse_time(value) is None


def test_claim_with_only_a_negative_model_time_is_left_out():
    transcript = {
        "text": "Hello. Mars is red. Bye.",
        "words": [
            {"word": "Hello.", "start": 0.0, "end": 0.5},
            {"word": "Bye.", "start": 199.0, "end": 200.0},
        ],
    }
    raw = json.dumps({"claims": [
        {"text": "Mars is red.", "transcript_span": "Mars is red", "start": "-0:05", "end": "0:10"},
    ]})
    skipped = []
    assert parse_claims(raw, transcript, skipped=skipped) == []
    assert skipped == [{"text": "Mars is red.", "reason": SKIP_NO_TIME}]

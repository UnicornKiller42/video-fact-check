"""A {"claims": ...} object nested in a broken claim object was read.

Patch 36 went on after a broken object from the point where it broke, so
an object nested in it after that point, such as {"claims": []} in a claim
with a missing comma, was taken as the reply. The run then found no claims
where the reply was unreadable.
"""

import json
import time
from pathlib import Path

import pytest

from vfc.claims import ClaimsParseError, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "NASA landed twelve astronauts on the Moon in 1969.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}


@pytest.mark.parametrize(
    "raw",
    [
        "[" + json.dumps(CLAIM) + ', {"text": "B" "x": {"claims": [1]}}]',
        "[" + json.dumps(CLAIM) + ', {"text": "B", "m": {"a": 1 "b": 2}, "x": {"claims": []}}]',
        "[" + json.dumps(CLAIM) + ', {"text": "B" "x": {"note": "}", "claims": []}}]',
        "[" + json.dumps(CLAIM) + ', {"text": "B" "x": [{"claims": []}]',
    ],
)
def test_claims_object_nested_in_a_broken_claim_is_a_parse_error(raw):
    transcript = json.loads(FIXTURE.read_text())
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)


@pytest.mark.parametrize(
    "example",
    [
        'Format: [{"text": "claim" "meta": {"a": "{"}}, ...]\n',
        'Format: [{"text": "claim", "start": <seconds>, "end": [0, 1]}, ...]\n',
    ],
)
def test_claims_after_a_broken_format_object_are_still_read(example):
    transcript = json.loads(FIXTURE.read_text())
    raw = example + json.dumps({"claims": [CLAIM]})
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


def test_long_broken_reply_is_read_quickly():
    transcript = json.loads(FIXTURE.read_text())
    raw = "[" + json.dumps(CLAIM) + ", " + '{"a": 1 "b": [' * 20000
    began = time.perf_counter()
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)
    assert time.perf_counter() - began < 2

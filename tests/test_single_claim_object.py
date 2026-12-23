"""One claim given as an object, not a list of one, still counts.

With a single claim the model often writes "claims": {"text": ...,
"transcript_span": ...}. That was read as no list at all, so the run ended
with "The model's list of claims could not be read" and nothing was checked.
A verdict's single source written as an object was already read as one.
"""

import json
from pathlib import Path

import pytest

from vfc.claims import ClaimsParseError, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "Twelve astronauts landed on the Moon.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}


def test_single_claim_object_is_read_as_one_claim():
    transcript = json.loads(FIXTURE.read_text())
    claims = parse_claims(json.dumps({"claims": CLAIM}), transcript)
    assert [c.text for c in claims] == [CLAIM["text"]]


def test_single_opinion_object_is_still_left_out():
    transcript = json.loads(FIXTURE.read_text())
    assert parse_claims(json.dumps({"claims": {**CLAIM, "kind": "opinion"}}), transcript) == []


@pytest.mark.parametrize("value", [5, "none", True])
def test_other_claim_types_are_still_a_parse_error(value):
    with pytest.raises(ClaimsParseError):
        parse_claims(json.dumps({"claims": value}), {"text": ""})

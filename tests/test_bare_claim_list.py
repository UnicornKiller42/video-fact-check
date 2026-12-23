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


# Models often answer with the list alone instead of {"claims": [...]}.
# The first claim object inside it was read as the whole reply, which has
# no "claims" key, so every claim was lost and the report said none were found.
@pytest.mark.parametrize(
    "raw",
    [
        json.dumps([CLAIM]),
        "```json\n" + json.dumps([CLAIM], indent=2) + "\n```",
        "Here are the claims:\n" + json.dumps([CLAIM]),
    ],
)
def test_a_bare_list_of_claims_is_read(raw):
    transcript = json.loads(FIXTURE.read_text())
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


def test_the_claims_object_still_wins_over_a_list_in_prose():
    transcript = json.loads(FIXTURE.read_text())
    raw = "Notes [1] [2]\n" + json.dumps({"claims": [CLAIM]})
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


def test_a_cut_off_bare_list_is_still_a_parse_error():
    with pytest.raises(ClaimsParseError):
        parse_claims('[{"text": "Twelve', {"text": ""})


def test_an_empty_list_in_prose_does_not_hide_the_claims():
    transcript = json.loads(FIXTURE.read_text())
    raw = "No opinions found ([]), facts below.\n" + json.dumps({"claims": [CLAIM]})
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


# A bare list broken after its first claim was read as that one claim
# object, which has no "claims" key, so the run ended with "No checkable
# claims found." and exit 0 instead of saying the reply could not be read.
@pytest.mark.parametrize(
    "raw",
    [
        "[" + json.dumps(CLAIM) + ', {"text": "B", "quo',
        "Here are the claims:\n[" + json.dumps(CLAIM) + ' {"text": "B"}]',
    ],
)
def test_a_bare_list_broken_after_a_claim_is_a_parse_error(raw):
    transcript = json.loads(FIXTURE.read_text())
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)

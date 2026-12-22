"""A bare claim list is read past a stray {" in the prose before it.

A '{"' in prose has no key and colon, so it is no object, but the check
for "an object comes first" still counted it, and the reply's list was
read as its first claim alone, which has no "claims" key: every claim
was lost.
"""

import json
from pathlib import Path

import pytest

from vfc.claims import parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "Twelve astronauts landed on the Moon.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}


@pytest.mark.parametrize(
    "prose",
    [
        'I left a stray {" here, sorry. ',
        'Each claim starts with {" and ends with "}. Reply: ',
    ],
)
def test_bare_list_after_stray_brace_quote_keeps_its_claims(prose):
    transcript = json.loads(FIXTURE.read_text())
    claims = parse_claims(prose + json.dumps([CLAIM]), transcript)
    assert [c.text for c in claims] == [CLAIM["text"]]


def test_object_with_a_key_before_a_list_still_comes_first():
    # A real object before the list is still the reply, as before.
    transcript = json.loads(FIXTURE.read_text())
    raw = json.dumps({"claims": [CLAIM]}) + " " + json.dumps([{"text": "x"}])
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]

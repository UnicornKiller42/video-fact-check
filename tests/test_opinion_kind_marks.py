"""A claim marked "Opinion." or "**opinion**" is left out like "opinion".

parse_claims dropped case and spaces from kind but not the marks around it,
so a claim the model called an opinion with a full stop after it was
searched for and judged as a fact. The verdict label already had its marks
dropped.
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


@pytest.mark.parametrize("kind", ["Opinion.", " opinion ", "**opinion**", '"Opinion"'])
def test_opinion_with_marks_is_left_out(kind):
    transcript = json.loads(FIXTURE.read_text())
    assert parse_claims(json.dumps({"claims": [{**CLAIM, "kind": kind}]}), transcript) == []


@pytest.mark.parametrize("kind", ["Fact.", "opinionated", "not an opinion"])
def test_other_kinds_are_still_checked(kind):
    transcript = json.loads(FIXTURE.read_text())
    claims = parse_claims(json.dumps({"claims": [{**CLAIM, "kind": kind}]}), transcript)
    assert [c.text for c in claims] == [CLAIM["text"]]

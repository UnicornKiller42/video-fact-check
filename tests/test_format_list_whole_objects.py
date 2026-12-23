"""A format example with whole objects before its "..." hid the claims.

Patch 35 read the {"claims": [...]} object after a broken bare list, but it
took the first object in the reply. A format example such as
[{"text": "claim", "start": 0.0, "end": 1.0}, ...] holds a whole object
first, which has no "claims" key, so every claim was still lost.
"""

import json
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
    "example",
    [
        'Format: [{"text": "claim", "transcript_span": "quote", "start": 0.0, "end": 1.0}, ...]\n',
        'Shape: [{"text": "...", "transcript_span": "..."}, {...}]\n\n',
        'Shape: [{"text": "a ] b [", "start": 0}, {"text": "{x}"}, …]\n',
    ],
)
def test_format_list_with_whole_objects_before_the_claims(example):
    transcript = json.loads(FIXTURE.read_text())
    raw = example + json.dumps({"claims": [CLAIM]})
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


@pytest.mark.parametrize(
    "raw",
    [
        "[" + json.dumps(CLAIM) + ", " + json.dumps(CLAIM) + ', {"text": "B", "quo',
        "[" + json.dumps(CLAIM) + ', {"text": "B", "x": {"claims": [1]}, ...',
        "[" + json.dumps(CLAIM) + ', {"text": "B"}, {"text": "C", "y": {"claims": []} ...',
    ],
)
def test_broken_claim_list_with_whole_objects_is_still_a_parse_error(raw):
    transcript = json.loads(FIXTURE.read_text())
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)

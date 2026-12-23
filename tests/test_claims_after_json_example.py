"""Claims are read when a ```json block with another object comes first.

The model sometimes shows an example or a quoted snippet as JSON in its own
``` block before the claims. The fence was matched from the first "{" to the
last "}", so that first object was taken as the reply: it has no "claims"
key, and every claim was lost with no error.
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
EXAMPLE = {"text": "an example claim", "transcript_span": "an example"}


@pytest.mark.parametrize("example_fence", ["```json", "```"])
@pytest.mark.parametrize("reply", [{"claims": [CLAIM]}, [CLAIM]])
def test_claims_after_a_json_example_are_read(example_fence, reply):
    transcript = json.loads(FIXTURE.read_text())
    raw = (
        "For example:\n" + example_fence + "\n" + json.dumps(EXAMPLE, indent=2) + "\n```\n\n"
        "```json\n" + json.dumps(reply, indent=2) + "\n```"
    )
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


def test_a_lone_fenced_object_without_claims_is_still_read_as_before():
    transcript = json.loads(FIXTURE.read_text())
    assert parse_claims("```json\n" + json.dumps(EXAMPLE) + "\n```", transcript) == []

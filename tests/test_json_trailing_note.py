import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.claims import ClaimsParseError, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


def _judge(monkeypatch, raw):
    monkeypatch.setattr(pipeline, "complete", lambda *args: raw)
    return pipeline.judge_claim("fake", "fake-model", "claim", [])


@pytest.mark.parametrize(
    "raw",
    [
        '{"verdict": "contradicted", "confidence": 0.7}\nNote: passage {2} was off-topic.',
        'For claim {1}: {"verdict": "contradicted", "confidence": 0.7}',
        '{"verdict": "contradicted", "confidence": 0.7}\n{"verdict": "supported"}',
    ],
)
def test_unfenced_verdict_with_prose_braces_is_parsed(monkeypatch, raw):
    result = _judge(monkeypatch, raw)
    assert result["verdict"] == "contradicted"
    assert result["confidence"] == 0.7


def test_truncated_verdict_is_still_unverifiable(monkeypatch):
    result = _judge(monkeypatch, '{"verdict": "contradicted", "confid')
    assert result["verdict"] == "unverifiable"
    assert result["confidence"] == 0.0


def test_claims_with_a_trailing_note_in_braces_are_kept():
    transcript = json.loads(FIXTURE.read_text())
    claim = {
        "text": "Twelve astronauts landed on the Moon.",
        "transcript_span": "landed twelve astronauts on the Moon",
        "start": 1.0,
        "end": 3.0,
    }
    raw = json.dumps({"claims": [claim]}) + "\nI left out opinions such as {that one}."
    claims = parse_claims(raw, transcript)
    assert [c.text for c in claims] == [claim["text"]]


def test_truncated_claim_list_is_a_parse_error():
    with pytest.raises(ClaimsParseError):
        parse_claims('{"claims": [{"text": "Twelve', {"text": ""})

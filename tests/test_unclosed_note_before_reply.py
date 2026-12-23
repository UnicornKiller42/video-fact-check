"""A reply after a broken note that never closes was lost.

Patches 37 and 38 went on after a broken object's closing "}", and gave up
when it had none. A note such as 'The format is `{"verdict": ...`', a reply
begun and dropped, or a stray inch mark '5\'10"' never closes, so the whole
reply on its own line after it was unreadable: the verdict became "could
not be parsed" and the claims a parse error. The scan now goes on at the
next line that starts with "{". An object nested in a broken one on the
same line, or indented under it, is still skipped.
"""

import json
import time
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.claims import ClaimsParseError, first_json_object, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "NASA landed twelve astronauts on the Moon in 1969.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}
VERDICT = {"verdict": "supported", "confidence": 0.8, "evidence": [], "reasoning": "r"}

NOTES = [
    'The format is `{"verdict": ...`.\n',
    'Format: {"verdict": "supported|contradicted", "evidence": [...]\n\n',
    '{"verdict": "supported", "confidence": 0.8,\nSorry, here is the full JSON:\n',
    'Note: {"height": 5\'10" tall}\n',
]


@pytest.mark.parametrize("note", NOTES)
def test_verdict_after_an_unclosed_note_is_read(note):
    raw = note + json.dumps(VERDICT)
    assert first_json_object(raw) == VERDICT
    assert pipeline._extract_json_object(raw) == VERDICT


@pytest.mark.parametrize(
    "note",
    [n.replace("verdict", "claims") for n in NOTES]
    + ['Format: [{"text": "claim", "start": <seconds>\n'],
)
def test_claims_after_an_unclosed_note_are_read(note):
    transcript = json.loads(FIXTURE.read_text())
    raw = note + json.dumps({"claims": [CLAIM]})
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


@pytest.mark.parametrize(
    "raw",
    [
        '{"verdict": "supported" "quoted": {"verdict": "contradicted"}',
        '{\n  "verdict": "supported"\n  "quoted": {"verdict": "contradicted"}\n',
        '{\n  "verdict": "supported"\n  "quoted":\n    {"verdict": "contradicted"}\n',
    ],
)
def test_verdict_nested_in_an_unclosed_reply_is_not_read(raw):
    with pytest.raises(ValueError):
        pipeline._extract_json_object(raw)


def test_claims_nested_in_an_unclosed_reply_are_a_parse_error():
    transcript = json.loads(FIXTURE.read_text())
    raw = '{\n  "claims": [\n    {"text": "B" "x": 1},\n    {"claims": []}\n'
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)


def test_many_unclosed_lines_are_read_quickly():
    raw = '{"a": 1 "b": [\n' * 20000
    began = time.perf_counter()
    with pytest.raises(ValueError):
        pipeline._extract_json_object(raw)
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, json.loads(FIXTURE.read_text()))
    assert time.perf_counter() - began < 2

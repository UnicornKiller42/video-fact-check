"""An object nested in a broken reply object was read as the reply.

first_json_object went on after a broken object from the point where it
broke, so an object nested in it after that point was returned. A claim
reply with a missing comma that held {"claims": []} gave no claims, and the
run said no checkable claims were found and exited 0; a verdict reply that
held a quoted {"verdict": ...} gave that verdict. Patch 37 fixed the same
scan in _claims_object.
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

BROKEN_WITH_NESTED = [
    '{"claims": [{"text":"B" "x":1}], "y": {"claims": []}}',
    '{"claims": [{"text": "B", "m": {"a": 1 "b": 2}}], "y": {"claims": []}}',
    '{"claims": [{"text": "B" "x": {"note": "}", "claims": []}}]}',
    '{"claims": [{"text": "B" "x": [{"claims": []}]}]}',
]


@pytest.mark.parametrize("raw", BROKEN_WITH_NESTED)
def test_nested_object_in_a_broken_one_is_not_returned(raw):
    with pytest.raises(ValueError):
        first_json_object(raw)


@pytest.mark.parametrize("raw", BROKEN_WITH_NESTED + ["```json\n" + BROKEN_WITH_NESTED[0] + "\n```"])
def test_claims_nested_in_a_broken_reply_are_a_parse_error(raw):
    transcript = json.loads(FIXTURE.read_text())
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)


def test_object_that_never_closes_is_unreadable():
    with pytest.raises(ValueError):
        first_json_object('{"claims": [{"text": "B" "x": 1}, {"claims": []}')


@pytest.mark.parametrize(
    "note",
    [
        'Note: {"a": 1 "b": {"c": 2}}\n',
        'Format: {"verdict": <label>, "evidence": [{"url": "..."}]}\n',
        'Shown as {"a": "x}" "b": 2} here. ',
    ],
)
def test_whole_reply_after_a_broken_note_is_still_read(note):
    assert first_json_object(note + json.dumps(VERDICT)) == VERDICT
    assert pipeline._extract_json_object(note + json.dumps(VERDICT)) == VERDICT
    transcript = json.loads(FIXTURE.read_text())
    raw = note + json.dumps({"claims": [CLAIM]})
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


@pytest.mark.parametrize(
    "raw",
    [
        '{"verdict": "supported" "quoted": {"verdict": "contradicted"}}',
        '```json\n{"verdict": "supported" "quoted": {"verdict": "contradicted"}}\n```',
    ],
)
def test_verdict_nested_in_a_broken_verdict_is_not_read(raw):
    with pytest.raises(ValueError):
        pipeline._extract_json_object(raw)


def test_long_broken_reply_is_read_quickly():
    raw = '{"a": 1 "b": [' * 20000
    began = time.perf_counter()
    with pytest.raises(ValueError):
        first_json_object(raw)
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, json.loads(FIXTURE.read_text()))
    assert time.perf_counter() - began < 2


def test_many_closed_broken_objects_are_read_quickly():
    raw = '{"a": 1 "b": [{"c": 2}]} ' * 20000 + json.dumps(VERDICT)
    began = time.perf_counter()
    try:
        first_json_object(raw)
    except ValueError:
        pass
    assert time.perf_counter() - began < 2

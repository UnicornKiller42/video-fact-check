"""A confidence written with a decimal comma, "0,85", is read as 0.85.

It failed float() and read as 0, so the report showed a verdict the model
was sure of at 0% (0.00 in report.md).
"""

import json

import pytest

import vfc.pipeline as pipeline
from vfc.pipeline import parse_confidence


@pytest.mark.parametrize(
    "value, expected",
    [("0,85", 0.85), (" 0,5 ", 0.5), ("85,5%", 0.855), ("85,5", 0.855), ("1,0", 1.0)],
)
def test_decimal_comma_is_read(value, expected):
    assert parse_confidence(value) == pytest.approx(expected)


@pytest.mark.parametrize("value", ["0,8,5", "0.8,5", ",85", "0,", "a,b"])
def test_other_commas_are_still_unreadable(value):
    assert parse_confidence(value) == 0.0


def test_verdict_keeps_a_decimal_comma_confidence(monkeypatch):
    reply = {"verdict": "supported", "confidence": "0,85", "reasoning": "r", "evidence": []}
    monkeypatch.setattr(pipeline, "complete", lambda *args: json.dumps(reply))
    result = pipeline.judge_claim("fake", "fake-model", "claim", [])
    assert result["confidence"] == pytest.approx(0.85)

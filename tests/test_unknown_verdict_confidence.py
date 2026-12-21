"""A verdict label vfc does not know gives unverifiable with no confidence."""

import json

import pytest

import vfc.pipeline as pipeline


def _judge(monkeypatch, **fields):
    monkeypatch.setattr(pipeline, "complete", lambda *args: json.dumps(fields))
    return pipeline.judge_claim("fake", "fake-model", "claim", [])


@pytest.mark.parametrize("label", ["false", "Mostly true", "partly supported", None, ""])
def test_unknown_label_drops_the_models_confidence(monkeypatch, label):
    result = _judge(monkeypatch, verdict=label, confidence=0.95)
    assert result["verdict"] == "unverifiable"
    # 0.95 was the model's certainty in a verdict that was not kept.
    assert result["confidence"] == 0.0


def test_unverifiable_from_the_model_keeps_its_confidence(monkeypatch):
    result = _judge(monkeypatch, verdict="unverifiable", confidence=0.7)
    assert result == {**result, "verdict": "unverifiable", "confidence": 0.7}

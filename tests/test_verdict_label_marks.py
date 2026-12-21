"""A verdict label wrapped in punctuation or Markdown is still read."""

import json

import pytest

import vfc.pipeline as pipeline


def _judge(monkeypatch, **fields):
    monkeypatch.setattr(pipeline, "complete", lambda *args: json.dumps(fields))
    return pipeline.judge_claim("fake", "fake-model", "claim", [])


@pytest.mark.parametrize(
    "label, expected",
    [
        ("Supported.", "supported"),
        ("**Contradicted**", "contradicted"),
        ('"misleading"', "misleading"),
        ("`supported`", "supported"),
        ("Contradicted!", "contradicted"),
    ],
)
def test_marks_around_the_label_are_dropped(monkeypatch, label, expected):
    assert _judge(monkeypatch, verdict=label, confidence=0.8)["verdict"] == expected


@pytest.mark.parametrize("label", ["supported (partly)", "not supported", "supported-ish", "."])
def test_other_words_still_make_it_unverifiable(monkeypatch, label):
    assert _judge(monkeypatch, verdict=label)["verdict"] == "unverifiable"

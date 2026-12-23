"""A verdict is read when a ```json block with another object comes first.

The model sometimes shows the passage it relied on, such as a table row, as
JSON in its own ```json block before the verdict. That first object was taken
as the reply: it has no verdict, so the claim was marked unverifiable with no
reasoning, and as it read as an object the reply was cached that way.
"""

import json

import pytest

import vfc.pipeline as pipeline

VERDICT = {
    "verdict": "supported",
    "confidence": 0.9,
    "reasoning": "The census gives the same figure.",
    "evidence": [{"url": "https://a.example.test/", "quote": "3,850,000 people"}],
}
PASSAGE = {"city": "Berlin", "population": 3850000, "year": 2023}


def _judge(monkeypatch, raw):
    monkeypatch.setattr(pipeline, "complete", lambda *args: raw)
    return pipeline.judge_claim("fake", "fake-model", "claim", [])


@pytest.mark.parametrize("passage_fence", ["```json", "```"])
def test_verdict_after_a_json_passage_is_read(monkeypatch, passage_fence):
    raw = (
        "The page shows:\n" + passage_fence + "\n" + json.dumps(PASSAGE, indent=2) + "\n```\n\n"
        "```json\n" + json.dumps(VERDICT, indent=2) + "\n```"
    )
    result = _judge(monkeypatch, raw)
    assert result["verdict"] == "supported"
    assert result["confidence"] == 0.9
    assert result["evidence"] == VERDICT["evidence"]


def test_a_lone_object_without_verdict_is_still_read_as_before(monkeypatch):
    result = _judge(monkeypatch, "```json\n" + json.dumps(PASSAGE) + "\n```")
    assert result["verdict"] == "unverifiable"
    assert result["reasoning"] == ""

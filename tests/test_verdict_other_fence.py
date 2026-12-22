"""A verdict in a ```json block is read past other ``` blocks.

The verdict reader took the text of the first ``` block. When the model
first showed the passage it relied on in a block of its own, or a quote held
"```", that text was no JSON object, the verdict was lost and the claim was
marked unverifiable. The claim reader already looked for the block that
holds the object.
"""

import json

import pytest

import vfc.pipeline as pipeline

VERDICT = {
    "verdict": "contradicted",
    "confidence": 0.8,
    "reasoning": "The page gives another year.",
    "evidence": [{"url": "https://a.example.test/", "quote": "It landed in 1969."}],
}


def _judge(monkeypatch, raw):
    monkeypatch.setattr(pipeline, "complete", lambda *args: raw)
    return pipeline.judge_claim("fake", "fake-model", "claim", [])


@pytest.mark.parametrize(
    "raw",
    [
        "The passage says:\n```\nIt landed in 1969.\n```\n\n```json\n"
        + json.dumps(VERDICT, indent=2)
        + "\n```",
        "Checked with ```grep``` first.\n```json\n" + json.dumps(VERDICT) + "\n```",
    ],
)
def test_verdict_after_another_fenced_block_is_read(monkeypatch, raw):
    result = _judge(monkeypatch, raw)
    assert result["verdict"] == "contradicted"
    assert result["confidence"] == 0.8


def test_verdict_whose_quote_holds_a_fence_is_read(monkeypatch):
    verdict = {**VERDICT, "evidence": [{"url": "https://a.example.test/", "quote": "Run ```make``` now."}]}
    result = _judge(monkeypatch, "```json\n" + json.dumps(verdict) + "\n```")
    assert result["verdict"] == "contradicted"
    assert result["evidence"] == verdict["evidence"]

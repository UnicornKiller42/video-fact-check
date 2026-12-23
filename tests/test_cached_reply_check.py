"""A cached model reply that the check rejects is asked again, not reused.

A reply that check rejects is not kept, but one already in the cache was
returned without the check: an unreadable verdict, or a claim list with no
claims, kept by an older vfc or a hand edit, gave "could not be parsed" or
"No checkable claims found." on every rerun without asking the model again.
"""

import json

import vfc.pipeline as pipeline
from vfc.cache import DiskCache

VERDICT = json.dumps({"verdict": "supported", "confidence": 0.9, "evidence": []})
CLAIMS = json.dumps(
    {
        "claims": [
            {
                "text": "Twelve astronauts landed on the Moon.",
                "transcript_span": "landed twelve astronauts on the Moon",
                "start": 1.0,
                "end": 3.0,
            }
        ]
    }
)
TRANSCRIPT = {"text": "Apollo landed twelve astronauts on the Moon.", "words": []}


def _model(monkeypatch, replies):
    calls = []

    def fake_complete(provider, model, system, user):
        calls.append(system)
        return replies.pop(0)

    monkeypatch.setattr(pipeline, "complete", fake_complete)
    return calls


def test_cached_unreadable_verdict_is_asked_again(tmp_path, monkeypatch):
    cache = DiskCache(tmp_path)
    user = pipeline.model_json({"claim": "claim", "passages": []}, indent=2)
    calls = _model(monkeypatch, ["no json here", VERDICT])
    # Kept without the check, as an older vfc did.
    pipeline.cached_complete(cache, "fake", "m", pipeline.VERDICT_SYSTEM, user)

    verdict = pipeline.judge_claim("fake", "m", "claim", [], cache)
    assert verdict["verdict"] == "supported"
    assert len(calls) == 2
    # The readable reply took its place.
    assert pipeline.judge_claim("fake", "m", "claim", [], cache)["verdict"] == "supported"
    assert len(calls) == 2


def test_cached_claim_list_without_claims_is_asked_again(tmp_path, monkeypatch):
    cache = DiskCache(tmp_path)
    request = pipeline.claim_request(TRANSCRIPT, 5)
    calls = _model(monkeypatch, [json.dumps({"claims": []}), CLAIMS])
    pipeline.cached_complete(cache, "fake", "m", pipeline.CLAIM_SYSTEM, request)

    raw = pipeline.cached_complete(
        cache,
        "fake",
        "m",
        pipeline.CLAIM_SYSTEM,
        request,
        check=lambda raw: pipeline._require_claims(raw, TRANSCRIPT, 5),
    )
    assert raw == CLAIMS
    assert len(calls) == 2


def test_cached_readable_reply_is_still_reused(tmp_path, monkeypatch):
    cache = DiskCache(tmp_path)
    calls = _model(monkeypatch, [VERDICT])
    assert pipeline.judge_claim("fake", "m", "claim", [], cache)["verdict"] == "supported"
    assert pipeline.judge_claim("fake", "m", "claim", [], cache)["verdict"] == "supported"
    assert len(calls) == 1

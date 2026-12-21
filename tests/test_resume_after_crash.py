"""A run stopped late keeps its model replies, so a rerun reuses them."""

import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.claims import ClaimsParseError
from vfc.errors import ServiceError

TRANSCRIPT = {
    "text": "Apollo landed twelve astronauts on the Moon. The Moon is far away.",
    "words": [],
}
CLAIMS = json.dumps(
    {
        "claims": [
            {
                "text": "Twelve astronauts landed on the Moon.",
                "transcript_span": "landed twelve astronauts on the Moon",
                "start": 1.0,
                "end": 3.0,
            },
            {
                "text": "The Moon is far away.",
                "transcript_span": "The Moon is far away",
                "start": 4.0,
                "end": 5.0,
            },
        ]
    }
)
VERDICT = json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})


@pytest.fixture
def model(monkeypatch):
    """Fake model; state["fail_on"] makes that verdict call raise."""
    state = {"calls": [], "fail_on": None, "claims_reply": CLAIMS, "error": ServiceError}

    def fake_complete(provider, model_name, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            state["calls"].append("claims")
            return state["claims_reply"]
        claim = json.loads(user)["claim"]
        if claim == state["fail_on"]:
            raise state["error"]("The OpenAI API request failed: HTTP 500")
        state["calls"].append(claim)
        return VERDICT

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: TRANSCRIPT)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    # Each claim needs a readable page, or no verdict call is made for it.
    monkeypatch.setattr(
        pipeline,
        "search",
        lambda q, limit, backend: [{"url": "https://example.test/moon", "title": "Moon"}],
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "Twelve astronauts walked on the Moon.")
    return state


def _run(tmp_path, model_name=None):
    source = tmp_path / "clip.mp4"
    source.write_text("video")
    return pipeline.run(
        str(source),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=model_name,
        provider=None,
        max_claims=5,
        dry_run=False,
    )


@pytest.mark.parametrize("error", [ServiceError, KeyboardInterrupt])
def test_rerun_after_a_late_stop_asks_only_for_what_is_missing(model, tmp_path, error):
    model["fail_on"] = "The Moon is far away."
    model["error"] = error
    with pytest.raises(error):
        _run(tmp_path)
    assert model["calls"] == ["claims", "Twelve astronauts landed on the Moon."]

    model["fail_on"] = None
    model["calls"].clear()
    report = _run(tmp_path)
    assert model["calls"] == ["The Moon is far away."]
    assert len(report["claims"]) == 2

    # A third run is answered from the cache alone.
    model["calls"].clear()
    _run(tmp_path)
    assert model["calls"] == []


def test_unreadable_claim_list_is_not_kept(model, tmp_path):
    model["claims_reply"] = "Sorry, I can't do that."
    with pytest.raises(ClaimsParseError):
        _run(tmp_path)
    model["claims_reply"] = CLAIMS
    model["calls"].clear()
    report = _run(tmp_path)
    assert model["calls"][0] == "claims"
    assert len(report["claims"]) == 2


def test_claim_list_with_no_claims_is_not_kept(model, tmp_path):
    model["claims_reply"] = json.dumps({"claims": []})
    report = _run(tmp_path)
    assert report["claims"] == []
    model["claims_reply"] = CLAIMS
    model["calls"].clear()
    report = _run(tmp_path)
    assert model["calls"][0] == "claims"
    assert len(report["claims"]) == 2


def test_unreadable_verdict_is_not_kept(model, tmp_path, monkeypatch):
    replies = iter(["no json here", VERDICT])
    calls = []

    def fake_complete(provider, model_name, system, user):
        calls.append(system)
        return replies.__next__()

    monkeypatch.setattr(pipeline, "complete", fake_complete)
    first = pipeline.judge_claim("fake", "m", "claim", [], pipeline.DiskCache(tmp_path))
    second = pipeline.judge_claim("fake", "m", "claim", [], pipeline.DiskCache(tmp_path))
    assert first["reasoning"] == "The model's verdict response could not be parsed."
    assert second["verdict"] == "unverifiable" and second["reasoning"] == ""
    assert len(calls) == 2


def test_another_model_is_asked_again(model, tmp_path):
    _run(tmp_path, model_name="model-a")
    model["calls"].clear()
    _run(tmp_path, model_name="model-b")
    assert model["calls"][0] == "claims"
    assert len(model["calls"]) == 3

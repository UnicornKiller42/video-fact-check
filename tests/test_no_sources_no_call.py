"""A claim with no readable source page is not sent to the model."""

import json
from pathlib import Path

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "Twelve astronauts landed on the Moon.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}


def _run(monkeypatch, tmp_path, hits, fetch):
    transcript = json.loads(FIXTURE.read_text())
    verdict_calls = []

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps({"claims": [CLAIM]})
        verdict_calls.append(json.loads(user)["passages"])
        return json.dumps(
            {"verdict": "supported", "confidence": 0.9, "reasoning": "Made up.", "evidence": []}
        )

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: hits)
    monkeypatch.setattr(pipeline, "fetch_page", fetch)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    report = pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
        search_choice="tavily",
    )
    return report, verdict_calls


def _fail(url):
    raise OSError("403 Forbidden")


def test_no_search_results_make_no_verdict_call(monkeypatch, tmp_path):
    report, calls = _run(monkeypatch, tmp_path, [], _fail)
    assert calls == []
    claim = report["claims"][0]
    assert claim["verdict"] == "unverifiable"
    assert claim["confidence"] == 0.0
    assert claim["evidence"] == []
    # Nothing was found, so the report must not say pages could not be read.
    assert claim["reasoning"] == "The search found no pages for this claim."


def test_pages_that_all_fail_make_no_verdict_call(monkeypatch, tmp_path):
    hits = [{"url": f"https://{name}.example.test/", "title": name} for name in "abc"]
    report, calls = _run(monkeypatch, tmp_path, hits, _fail)
    assert calls == []
    assert report["claims"][0]["verdict"] == "unverifiable"
    assert report["claims"][0]["reasoning"] == "No source page could be read for this claim."


def test_a_readable_page_still_gets_a_verdict_call(monkeypatch, tmp_path):
    hits = [{"url": "https://a.example.test/", "title": "a"}]
    _, calls = _run(monkeypatch, tmp_path, hits, lambda url: "Twelve astronauts.")
    assert len(calls) == 1

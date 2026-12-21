import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


@pytest.fixture
def fakes(monkeypatch):
    calls = {"transcribe": 0, "search": [], "llm": 0}
    transcript = json.loads(FIXTURE.read_text())

    def fake_transcribe(audio, cache=None):
        calls["transcribe"] += 1
        return transcript

    def fake_complete(provider, model, system, user):
        calls["llm"] += 1
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps(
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
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    def fake_search(query, limit, backend):
        calls["search"].append(backend)
        return [{"url": f"https://{backend}.example.test/a"}]

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", fake_search)
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "page")
    for name in ("TAVILY_API_KEY", "BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY", "VFC_ALLOW_DDG"):
        monkeypatch.delenv(name, raising=False)
    return calls


def _run(source, tmp_path, search_choice):
    return pipeline.run(
        source,
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
        search_choice=search_choice,
    )


def test_switching_search_backend_does_not_reuse_other_backends_hits(fakes, tmp_path, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    _run(str(clip), tmp_path, "tavily")
    report = _run(str(clip), tmp_path, "brave")
    assert fakes["search"] == ["tavily", "brave"]
    # Same backend again is still a cache hit.
    _run(str(clip), tmp_path, "brave")
    assert fakes["search"] == ["tavily", "brave"]
    assert report["claims"][0]["text"]


def test_missing_search_key_reported_before_transcription(fakes, tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    with pytest.raises(SystemExit) as caught:
        _run(str(clip), tmp_path, None)
    assert "TAVILY_API_KEY" in str(caught.value)
    assert fakes["transcribe"] == 0
    assert fakes["llm"] == 0

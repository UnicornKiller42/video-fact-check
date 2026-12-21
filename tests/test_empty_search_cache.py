"""A search that found nothing is asked again on the next run."""

import json
from pathlib import Path

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
PAGE = "Twelve astronauts walked on the Moon between 1969 and 1972."
URL = "https://example.test/apollo"


def _setup(monkeypatch, results):
    transcript = json.loads(FIXTURE.read_text())
    searches = []

    def fake_complete(provider, model, system, user):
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
        passages = json.loads(user)["passages"]
        if not passages:
            return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})
        quote = {"url": URL, "quote": "Twelve astronauts walked on the Moon"}
        return json.dumps({"verdict": "supported", "confidence": 0.9, "evidence": [quote]})

    def fake_search(query, limit, backend):
        searches.append(query)
        return results.pop(0)

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", fake_search)
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: PAGE)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    return searches


def _run(clip, tmp_path):
    return pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
        search_choice="tavily",
    )


def test_empty_search_result_is_searched_again(monkeypatch, tmp_path):
    # A rate-limited or briefly failing search can come back with no results.
    searches = _setup(monkeypatch, [[], [{"url": URL, "title": "Apollo"}]])
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    first = _run(clip, tmp_path)
    assert first["claims"][0]["verdict"] == "unverifiable"
    second = _run(clip, tmp_path)
    assert len(searches) == 2
    assert second["claims"][0]["verdict"] == "supported"
    assert second["claims"][0]["evidence"][0]["url"] == URL


def test_search_with_results_is_still_cached(monkeypatch, tmp_path):
    searches = _setup(monkeypatch, [[{"url": URL, "title": "Apollo"}]])
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    _run(clip, tmp_path)
    _run(clip, tmp_path)
    assert len(searches) == 1

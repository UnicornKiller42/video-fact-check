"""Pages cached before byte order marks and more block tags were read are fetched again.

A page kept by an older vfc holds the text it read then, such as "CafÃ©"
for a UTF-8 page with a mark. That text is no longer read, so the page is
fetched again, while the cached search results are still used.
"""

import json
from pathlib import Path

from vfc import pipeline
from vfc.cache import DiskCache

URL = "https://example.test/a"
CLAIM = "NASA landed twelve astronauts."


def _run(monkeypatch, tmp_path, fetches, searches, asked):
    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            claim = {"text": CLAIM, "transcript_span": "NASA landed", "start": 0.0, "end": 1.0}
            return json.dumps({"claims": [claim]})
        asked.append(user)
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    transcript = {"text": "NASA landed twelve astronauts.", "words": []}
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: dict(transcript))
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "resolve_search", lambda choice: "fake")
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: searches.append(q) or [{"url": URL}]
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: fetches.append(url) or "Café today")
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF")
    pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )


def test_page_cached_by_an_older_vfc_is_fetched_again(monkeypatch, tmp_path):
    cache = DiskCache(tmp_path / "cache")
    cache.set("page", URL, "ï»¿CafÃ© today")
    cache.set("page-v2", URL, "Café today Draft never shown")
    cache.set("page-v3", URL, "Café today Draft never shown")
    cache.set("search", f"fake\n{CLAIM}", [{"url": URL}])
    fetches, searches, asked = [], [], []
    _run(monkeypatch, tmp_path, fetches, searches, asked)
    assert fetches == [URL]
    assert searches == []
    assert "Café today" in asked[0] and "CafÃ©" not in asked[0]
    assert "Draft never shown" not in asked[0]
    # A rerun reads the page fetched afresh from the cache.
    _run(monkeypatch, tmp_path, fetches, searches, asked)
    assert fetches == [URL]
    assert DiskCache(tmp_path / "cache").get(pipeline.PAGE_CACHE, URL) == "Café today"


def test_readme_names_the_page_folder():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert f"cache's `{pipeline.PAGE_CACHE}` folder" in readme
    assert (
        "The `page`, `page-v2` and `page-v3` folders an older vfc wrote are no longer read"
        in readme
    )

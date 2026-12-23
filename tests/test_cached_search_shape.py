"""Cached search results vfc cannot read are searched again, not a traceback.

The transcript and page cache reads check what they find; the search one
took any JSON value, so a dict, or a list of strings in place of result
objects, from a hand edit or another tool's file, ended a real run with
AttributeError after the transcription and claim calls were paid for.
"""

import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache

PAGE = "Twelve astronauts walked on the Moon between 1969 and 1972."
URL = "https://example.test/apollo"
CLAIM = "Twelve astronauts landed on the Moon."
TRANSCRIPT = json.loads((Path(__file__).parent / "fixtures" / "transcript.json").read_text())
GOOD = [{"url": URL, "title": "Apollo"}]

UNREADABLE = [
    {"url": URL, "title": "Apollo"},
    {"results": GOOD},
    [URL],
    [None],
    [GOOD[0], "https://other.example/"],
    [{"url": 7, "title": "Apollo"}],
    [{"url": [URL]}],
    "https://example.test/apollo",
    5,
]


@pytest.fixture
def fakes(monkeypatch):
    searches = []

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            claim = {
                "text": CLAIM,
                "transcript_span": "landed twelve astronauts on the Moon",
                "start": 1.0,
                "end": 3.0,
            }
            return json.dumps({"claims": [claim]})
        quote = {"url": URL, "quote": "Twelve astronauts walked on the Moon"}
        return json.dumps({"verdict": "supported", "confidence": 0.9, "evidence": [quote]})

    def fake_search(query, limit, backend):
        searches.append(query)
        return list(GOOD)

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: TRANSCRIPT)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", fake_search)
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: PAGE)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    return searches


def _run(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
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


def _cache(tmp_path):
    return DiskCache(tmp_path / "cache")


def _key():
    return f"tavily\n{CLAIM}"


@pytest.mark.parametrize("value", UNREADABLE, ids=range(len(UNREADABLE)))
def test_unreadable_cached_search_is_searched_again(fakes, tmp_path, value):
    _cache(tmp_path).set("search", _key(), value)
    report = _run(tmp_path)
    assert fakes == [CLAIM]
    assert report["claims"][0]["verdict"] == "supported"
    assert report["claims"][0]["evidence"][0]["url"] == URL
    # The new results replace the unreadable entry, so a rerun uses them.
    assert _cache(tmp_path).get("search", _key()) == GOOD
    _run(tmp_path)
    assert fakes == [CLAIM]


@pytest.mark.parametrize(
    "value",
    [GOOD, [{"url": URL}], [{"url": URL, "title": None}], [{"url": "", "title": "x"}, *GOOD]],
    ids=["full", "no-title", "null-title", "blank-url-first"],
)
def test_readable_cached_search_is_still_used(fakes, tmp_path, value):
    _cache(tmp_path).set("search", _key(), value)
    report = _run(tmp_path)
    assert fakes == []
    assert report["claims"][0]["verdict"] == "supported"


def test_empty_cached_search_is_still_searched_again(fakes, tmp_path):
    # Unchanged: no results is often a passing outage, so it is not reused.
    _cache(tmp_path).set("search", _key(), [])
    _run(tmp_path)
    assert fakes == [CLAIM]

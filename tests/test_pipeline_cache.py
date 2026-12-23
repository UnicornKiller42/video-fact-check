import json
import os
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


@pytest.fixture
def fakes(monkeypatch):
    calls = {"transcribe": [], "fetch": 0}
    transcript = json.loads(FIXTURE.read_text())

    def fake_prepare_audio(source, work):
        return Path(source)

    def fake_transcribe(audio, cache=None):
        calls["transcribe"].append(Path(audio).read_text())
        return transcript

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
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    monkeypatch.setattr(pipeline, "prepare_audio", fake_prepare_audio)
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: [{"url": "https://example.test/a"}]
    )
    return calls


def _run(source, tmp_path):
    return pipeline.run(
        source,
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )


def test_same_relative_name_in_two_folders_not_shared(fakes, tmp_path, monkeypatch):
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "clip.mp4").write_text(name)
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "page")
    monkeypatch.chdir(tmp_path / "one")
    _run("clip.mp4", tmp_path)
    monkeypatch.chdir(tmp_path / "two")
    _run("clip.mp4", tmp_path)
    assert fakes["transcribe"] == ["one", "two"]
    # Same file again is still a cache hit.
    _run("clip.mp4", tmp_path)
    assert len(fakes["transcribe"]) == 2


def test_modified_local_file_is_retranscribed(fakes, tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    clip.write_text("v1")
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "page")
    _run(str(clip), tmp_path)
    clip.write_text("version2")
    os.utime(clip, (1_000_000, 1_000_000))
    _run(str(clip), tmp_path)
    assert fakes["transcribe"] == ["v1", "version2"]


def test_url_transcript_key_unchanged():
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert pipeline.transcript_cache_key(url) == url


def test_failed_page_fetch_not_cached(fakes, tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    attempts = []

    def flaky_fetch(url):
        attempts.append(url)
        if len(attempts) == 1:
            raise OSError("network down")
        return "page text"

    monkeypatch.setattr(pipeline, "fetch_page", flaky_fetch)
    _run(str(clip), tmp_path)
    assert DiskCache(tmp_path / "cache").get(pipeline.PAGE_CACHE, "https://example.test/a") is None
    _run(str(clip), tmp_path)
    assert len(attempts) == 2
    assert DiskCache(tmp_path / "cache").get(pipeline.PAGE_CACHE, "https://example.test/a") == "page text"


def test_page_with_no_text_is_fetched_again(fakes, tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    replies = ["", "page text"]
    attempts = []

    def fetch(url):
        attempts.append(url)
        return replies.pop(0)

    monkeypatch.setattr(pipeline, "fetch_page", fetch)
    _run(str(clip), tmp_path)
    _run(str(clip), tmp_path)
    assert len(attempts) == 2
    assert DiskCache(tmp_path / "cache").get(pipeline.PAGE_CACHE, "https://example.test/a") == "page text"


def test_blank_page_cached_by_an_older_run_is_fetched_again(fakes, tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    DiskCache(tmp_path / "cache").set(pipeline.PAGE_CACHE, "https://example.test/a", "  \n")
    attempts = []

    def fetch(url):
        attempts.append(url)
        return "page text"

    monkeypatch.setattr(pipeline, "fetch_page", fetch)
    _run(str(clip), tmp_path)
    assert attempts == ["https://example.test/a"]

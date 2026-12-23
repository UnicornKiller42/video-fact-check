"""A cached transcript vfc cannot read is transcribed again, not a traceback.

Every other cache read checks the shape of what it finds; the transcript
lookup took any JSON value, so a list, a string or a dict without text or
words, from a hand edit or another tool's file, ended the run with
AttributeError, or reported "No speech found" for a video full of speech.
"""

import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache

TRANSCRIPT = {
    "text": "Apollo eleven landed in 1969.",
    "words": [
        {"word": "Apollo", "start": 0.0, "end": 0.5},
        {"word": "eleven", "start": 0.5, "end": 1.0},
        {"word": "landed", "start": 1.0, "end": 1.5},
        {"word": "in", "start": 1.5, "end": 1.7},
        {"word": "1969.", "start": 1.7, "end": 2.5},
    ],
}

UNREADABLE = [
    ["Apollo eleven landed in 1969."],
    "Apollo eleven landed in 1969.",
    7,
    {"text": None},
    {"text": 5, "words": None},
    {"words": "Apollo eleven"},
    {"text": "Apollo eleven landed in 1969.", "words": {"0": "Apollo"}},
    {"segments": [{"text": "Apollo eleven landed in 1969."}]},
    {"words": ["Apollo", "eleven", "landed", "in", "1969."]},
    {"text": "", "words": ["Apollo", "eleven"]},
    {"text": "Apollo eleven landed in 1969.", "words": [*TRANSCRIPT["words"], 5]},
]


@pytest.fixture
def fakes(monkeypatch):
    calls = {"transcribe": 0}

    def fake_transcribe(audio, cache=None):
        calls["transcribe"] += 1
        return TRANSCRIPT

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps(
                {
                    "claims": [
                        {
                            "text": "Apollo 11 landed in 1969.",
                            "transcript_span": "Apollo eleven landed in 1969.",
                            "start": 0.0,
                            "end": 2.5,
                        }
                    ]
                }
            )
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return calls


def _video(tmp_path: Path) -> str:
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"not really a video")
    return str(video)


def _cache_everywhere(tmp_path: Path, source: str, value) -> None:
    cache = DiskCache(tmp_path / "cache")
    for key in {pipeline.transcript_cache_key(source), *pipeline.transcript_cache_keys(source)}:
        cache.set("transcript", key, value)


def _run(source: str, tmp_path: Path, dry_run: bool = False):
    return pipeline.run(
        source,
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=3,
        dry_run=dry_run,
    )


@pytest.mark.parametrize("value", UNREADABLE, ids=range(len(UNREADABLE)))
def test_unreadable_cached_transcript_is_transcribed_again(fakes, tmp_path, value):
    source = _video(tmp_path)
    _cache_everywhere(tmp_path, source, value)
    report = _run(source, tmp_path)
    assert fakes["transcribe"] == 1
    assert report["no_speech"] is False
    assert [claim["text"] for claim in report["claims"]] == ["Apollo 11 landed in 1969."]
    # The new transcript replaces the unreadable one, so a rerun uses it.
    _run(source, tmp_path)
    assert fakes["transcribe"] == 1


@pytest.mark.parametrize("value", UNREADABLE, ids=range(len(UNREADABLE)))
def test_dry_run_counts_an_unreadable_transcript_as_not_cached(fakes, tmp_path, capsys, value):
    source = _video(tmp_path)
    _cache_everywhere(tmp_path, source, value)
    result = _run(source, tmp_path, dry_run=True)
    assert result["estimates"]["transcription_local"] == 1


@pytest.mark.parametrize(
    "value",
    [TRANSCRIPT, {"text": "", "words": []}, {"text": ""}, {"words": TRANSCRIPT["words"]}],
    ids=["full", "silent", "text-only", "words-only"],
)
def test_readable_cached_transcript_is_still_used(fakes, tmp_path, value):
    source = _video(tmp_path)
    _cache_everywhere(tmp_path, source, value)
    _run(source, tmp_path)
    assert fakes["transcribe"] == 0

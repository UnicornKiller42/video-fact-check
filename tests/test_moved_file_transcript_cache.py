"""A local file's transcript is found by its content, not where it lies.

The key held the file's absolute path and its modified time, so renaming
or moving a file, or copying it (which gives the copy a new time), made
the next run transcribe the whole video again.
"""

import json
import os
import shutil
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


@pytest.fixture
def transcribed(monkeypatch):
    calls = []
    transcript = json.loads(FIXTURE.read_text())

    def fake_transcribe(audio, cache=None):
        calls.append(Path(audio).read_text())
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

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: [{"url": "https://example.test/a"}]
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "page")
    return calls


def _run(source, tmp_path):
    return pipeline.run(
        str(source),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )


def test_renamed_file_is_not_transcribed_again(transcribed, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    _run(clip, tmp_path)
    moved = tmp_path / "archive" / "2026 talk.mp4"
    moved.parent.mkdir()
    clip.rename(moved)
    _run(moved, tmp_path)
    assert transcribed == ["video bytes"]


def test_copy_with_a_new_time_is_not_transcribed_again(transcribed, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    os.utime(clip, (1_000_000, 1_000_000))
    _run(clip, tmp_path)
    copy = tmp_path / "copy.mp4"
    shutil.copyfile(clip, copy)
    _run(copy, tmp_path)
    assert transcribed == ["video bytes"]


def test_dry_run_counts_a_moved_file_as_transcribed(transcribed, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    _run(clip, tmp_path)
    moved = tmp_path / "moved.mp4"
    clip.rename(moved)
    result = pipeline.run(
        str(moved),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=True,
    )
    assert result["estimates"]["transcription_local"] == 0


def test_transcript_kept_under_the_old_path_key_is_still_found(transcribed, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    transcript = json.loads(FIXTURE.read_text())
    DiskCache(tmp_path / "cache").set(
        "transcript", pipeline.transcript_cache_key(str(clip)), transcript
    )
    _run(clip, tmp_path)
    assert transcribed == []


def test_edited_file_is_still_transcribed_again(transcribed, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("first cut")
    _run(clip, tmp_path)
    clip.write_text("final cut")
    _run(clip, tmp_path)
    assert transcribed == ["first cut", "final cut"]

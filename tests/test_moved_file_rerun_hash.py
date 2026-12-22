"""A rerun of a moved or copied file does not read the whole file again.

A transcript found by the hash of the file's bytes was not kept under the
file's new path, size and time, so every rerun of a moved or copied video,
as after Ctrl-C, read all of it again to find the transcript.
"""

import json
import os
from pathlib import Path

import pytest

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


@pytest.fixture
def hashed(monkeypatch):
    hashes = []
    transcribed = []
    real = pipeline._file_content_key
    transcript = json.loads(FIXTURE.read_text())

    def counting(source):
        hashes.append(source)
        return real(source)

    def fake_transcribe(audio, cache=None):
        transcribed.append(Path(audio).read_text())
        return transcript

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            claim = {
                "text": "Twelve astronauts landed on the Moon.",
                "transcript_span": "landed twelve astronauts on the Moon",
                "start": 1.0,
                "end": 3.0,
            }
            return json.dumps({"claims": [claim]})
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    monkeypatch.setattr(pipeline, "_file_content_key", counting)
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: [{"url": "https://example.test/a"}]
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "page")
    return hashes, transcribed


def _run(source, tmp_path, dry_run=False):
    return pipeline.run(
        str(source),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=dry_run,
    )


def test_rerun_of_a_moved_file_does_not_hash_it_again(hashed, tmp_path):
    hashes, transcribed = hashed
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    _run(clip, tmp_path)
    moved = tmp_path / "moved.mp4"
    clip.rename(moved)
    _run(moved, tmp_path)
    assert len(hashes) == 2
    _run(moved, tmp_path)
    result = _run(moved, tmp_path, dry_run=True)
    assert len(hashes) == 2
    assert result["estimates"]["transcription_local"] == 0
    assert transcribed == ["video bytes"]


def test_rerun_of_a_copy_does_not_hash_it_again(hashed, tmp_path):
    hashes, transcribed = hashed
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    os.utime(clip, (1_000_000, 1_000_000))
    _run(clip, tmp_path)
    copy = tmp_path / "copy.mp4"
    copy.write_bytes(clip.read_bytes())
    _run(copy, tmp_path)
    _run(copy, tmp_path)
    assert len(hashes) == 2
    assert transcribed == ["video bytes"]


def test_moved_file_with_a_read_only_cache_gives_no_warning(hashed, tmp_path, capsys):
    hashes, transcribed = hashed
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    _run(clip, tmp_path)
    moved = tmp_path / "moved.mp4"
    clip.rename(moved)
    capsys.readouterr()
    folders = [tmp_path / "cache", *(p for p in (tmp_path / "cache").iterdir() if p.is_dir())]
    for folder in folders:
        os.chmod(folder, 0o555)
    try:
        _run(moved, tmp_path)
    finally:
        for folder in folders:
            os.chmod(folder, 0o755)
    assert "Could not write" not in capsys.readouterr().err
    assert transcribed == ["video bytes"]


def test_readme_says_a_file_already_run_at_its_path_is_found_without_reading_it():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert (
        "A file already run with the same path, size and modification time "
        "is found without reading it"
    ) in " ".join(readme.split())

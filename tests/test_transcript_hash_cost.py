"""A local file's bytes are hashed only when its own key finds nothing.

Hashing reads the whole file, which for a video of many gigabytes takes a
while. A rerun of a file that was not moved, as after Ctrl-C, was found by
its path, size and time with one stat before the hash key came in, and a
missing search key or an -o that cannot be written was reported at once.
"""

import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


@pytest.fixture
def hashed(monkeypatch):
    hashes = []
    real = pipeline._file_content_key

    def counting(source):
        hashes.append(source)
        return real(source)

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

    transcript = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(pipeline, "_file_content_key", counting)
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: [{"url": "https://example.test/a"}]
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "page")
    return hashes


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


def test_rerun_of_an_unmoved_file_does_not_hash_it_again(hashed, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    _run(clip, tmp_path)
    assert len(hashed) == 1
    _run(clip, tmp_path)
    result = _run(clip, tmp_path, dry_run=True)
    assert len(hashed) == 1
    assert result["estimates"]["transcription_local"] == 0


def test_missing_search_key_is_reported_before_the_file_is_hashed(
    hashed, monkeypatch, tmp_path
):
    def no_search(choice):
        raise SystemExit("no search key")

    monkeypatch.setattr(pipeline, "resolve_search", no_search)
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    with pytest.raises(SystemExit, match="no search key"):
        _run(clip, tmp_path)
    assert hashed == []


def test_unwritable_out_folder_is_reported_before_the_file_is_hashed(hashed, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video bytes")
    (tmp_path / "out").write_text("a file, not a folder")
    with pytest.raises(SystemExit):
        _run(clip, tmp_path)
    assert hashed == []


def test_readme_says_a_run_or_dry_run_may_read_the_whole_file():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "a run or dry run reads the whole file once" in readme
    assert "only after it has checked the keys and the `-o` folder" in readme
    assert "transcribed again when its size or modification time changed" in readme
    assert "same size and modification time reuses the old transcript" in readme

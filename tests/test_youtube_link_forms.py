"""One YouTube video is transcribed once, whichever form of its link is given."""

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache

TRANSCRIPT = {"text": "", "words": []}


def _setup(monkeypatch):
    transcribed = []

    def fake_prepare(source, work):
        transcribed.append(source)
        return work / "audio.wav"

    monkeypatch.setattr(pipeline, "prepare_audio", fake_prepare)
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: TRANSCRIPT)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    return transcribed


def _run(url, tmp_path, dry_run=False):
    return pipeline.run(
        url,
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=dry_run,
    )


@pytest.mark.parametrize(
    "first, second",
    [
        ("https://youtu.be/abc?si=share", "https://www.youtube.com/watch?v=abc"),
        ("https://www.youtube.com/watch?v=abc", "https://youtu.be/abc?si=share"),
        ("https://youtube.com/watch?v=abc", "https://m.youtube.com/watch?v=abc&t=5s"),
        ("https://www.youtube.com/shorts/abc", "https://youtu.be/abc"),
    ],
)
def test_another_form_of_the_same_link_reuses_the_transcript(monkeypatch, tmp_path, first, second):
    transcribed = _setup(monkeypatch)
    _run(first, tmp_path)
    _run(second, tmp_path)
    assert transcribed == [first]


def test_dry_run_counts_a_transcript_cached_under_another_form(monkeypatch, tmp_path, capsys):
    _setup(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    _run("https://youtu.be/abc", tmp_path)
    capsys.readouterr()
    report = _run("https://www.youtube.com/watch?v=abc&si=x", tmp_path, dry_run=True)
    assert report["estimates"]["transcription_api"] == 0


def test_transcript_cached_by_an_older_version_is_still_used(monkeypatch, tmp_path):
    transcribed = _setup(monkeypatch)
    DiskCache(tmp_path / "cache").set("transcript", "https://youtu.be/abc", TRANSCRIPT)
    _run("https://youtu.be/abc?si=share", tmp_path)
    assert transcribed == []


def test_other_videos_are_not_mixed_up(monkeypatch, tmp_path):
    transcribed = _setup(monkeypatch)
    _run("https://youtu.be/abc", tmp_path)
    _run("https://youtu.be/abd", tmp_path)
    _run("https://vimeo.com/123", tmp_path)
    assert transcribed == ["https://youtu.be/abc", "https://youtu.be/abd", "https://vimeo.com/123"]

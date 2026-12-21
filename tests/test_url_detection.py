from pathlib import Path

import pytest

import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod


@pytest.mark.parametrize(
    "source, expected",
    [
        ("https://youtu.be/abc", "https://youtu.be/abc"),
        ("HTTPS://youtu.be/abc", "https://youtu.be/abc"),
        ("Http://example.com/v.mp4", "http://example.com/v.mp4"),
        ("youtube.com/watch?v=abc", "https://youtube.com/watch?v=abc"),
        ("www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc"),
        ("youtu.be/abc", "https://youtu.be/abc"),
        ("talk.mp4", None),
        ("example.com/v.mp4", None),
    ],
)
def test_normalize_url(monkeypatch, tmp_path, source, expected):
    monkeypatch.chdir(tmp_path)
    assert transcribe_mod.normalize_url(source) == expected
    assert transcribe_mod.is_url(source) is (expected is not None)


def test_existing_local_path_named_like_youtube_stays_a_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "youtu.be").mkdir()
    (tmp_path / "youtu.be" / "abc").write_text("local")
    assert transcribe_mod.normalize_url("youtu.be/abc") is None


@pytest.mark.parametrize("source", ["HTTPS://youtu.be/abc", "youtube.com/watch?v=abc"])
def test_prepare_audio_downloads_url_forms(monkeypatch, tmp_path, source):
    monkeypatch.chdir(tmp_path)
    got = []
    monkeypatch.setattr(
        transcribe_mod, "download_audio", lambda url, work: got.append(url) or work / "a.wav"
    )
    transcribe_mod.prepare_audio(source, tmp_path / "work")
    assert got == [transcribe_mod.normalize_url(source)]


def test_cache_key_is_the_same_for_url_spellings(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    keys = {
        pipeline.transcript_cache_key(s)
        for s in ("https://youtu.be/abc", "HTTPS://youtu.be/abc", "youtu.be/abc")
    }
    assert keys == {"https://youtu.be/abc"}


def test_scheme_less_youtube_url_gets_deep_links(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(work))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: {"text": "", "words": []})
    monkeypatch.setattr(pipeline, "complete", lambda *a: '{"claims": []}')
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    report = pipeline.run(
        "youtube.com/watch?v=abc",
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )
    assert report["video_id"] == "abc"

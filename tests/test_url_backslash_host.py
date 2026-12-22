import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline


def _no_download(source, work):
    raise AssertionError("the link must be refused before any download")


def _main_error(monkeypatch, tmp_path, source):
    monkeypatch.setattr(pipeline, "prepare_audio", _no_download)
    with pytest.raises(SystemExit) as info:
        cli.main([source, "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c"), "--dry-run"])
    return info.value.code


@pytest.mark.parametrize(
    "source, shown",
    [
        ("https://evil.com\\@youtube.com/watch?v=abc", "https://evil.com\\@youtube.com/watch?v=abc"),
        ("HTTPS://evil.com\\@youtu.be/abc", "https://evil.com\\@youtu.be/abc"),
        ("https://youtube.com\\evil.com/watch?v=abc", "https://youtube.com\\evil.com/watch?v=abc"),
        ("https://evil.com\\?@youtube.com/watch?v=abc", "https://evil.com\\?@youtube.com/watch?v=abc"),
        ("https://evil.com\\\n@youtube.com/watch?v=abc", "https://evil.com\\@youtube.com/watch?v=abc"),
    ],
)
def test_backslash_before_the_path_is_refused(monkeypatch, tmp_path, source, shown):
    # urllib reads the host of "evil.com\@youtube.com" as youtube.com, while
    # browsers, and possibly yt-dlp, read "\" as "/" and the host as
    # evil.com: the report linked the YouTube video and kept the transcript
    # under its shared cache key while the audio might come from evil.com.
    code = _main_error(monkeypatch, tmp_path, source)
    # A string code exits with status 1, as other input errors do.
    assert isinstance(code, str)
    assert code == (
        "link has a backslash before its path, which browsers, and possibly "
        f"yt-dlp, read as another host: {shown}"
    )
    assert not (tmp_path / "c").exists() or not any((tmp_path / "c").rglob("*.json"))


def test_controls_in_a_refused_link_are_shown(monkeypatch, tmp_path):
    code = _main_error(monkeypatch, tmp_path, "https://evil\x1b[31m.com\\@youtube.com/x‮")
    assert code.endswith(": https://evil[U+001B][31m.com\\@youtube.com/x[U+202E]")


@pytest.mark.parametrize(
    "source",
    [
        "https://vimeo.com/a\\b",
        "https://youtube.com/watch?v=abc&x=a\\b",
        "https://youtube.com/watch?v=abc#a\\b",
    ],
)
def test_backslash_after_the_host_is_kept(monkeypatch, tmp_path, capsys, source):
    monkeypatch.setattr(pipeline, "prepare_audio", _no_download)
    cli.main([source, "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c"), "--dry-run"])
    assert "backslash" not in capsys.readouterr().out


def test_local_file_with_a_backslash_is_not_a_link(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    code = _main_error(monkeypatch, tmp_path, "evil.com\\@youtube.com/watch")
    assert code == "file not found: evil.com\\@youtube.com/watch"

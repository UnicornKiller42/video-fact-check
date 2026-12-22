"""A path with a tab or line break prints on one line, with each shown as [U+XXXX]."""

import errno

import pytest

import vfc.cli as cli
from vfc.cache import DiskCache
from vfc.transcribe import prepare_audio


def _code(argv):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    return exc.value.code


def test_missing_input_file_in_dry_run(tmp_path):
    source = tmp_path / "talk\nfake.wav"
    code = _code([str(source), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c"), "--dry-run"])
    assert code == f"file not found: {tmp_path}/talk[U+000A]fake.wav"


def test_missing_input_file_in_prepare_audio(tmp_path):
    with pytest.raises(SystemExit) as exc:
        prepare_audio(str(tmp_path / "a\r\tb.wav"), tmp_path / "work")
    assert exc.value.code == f"file not found: {tmp_path}/a[U+000D][U+0009]b.wav"


def test_folder_input_in_dry_run(tmp_path):
    folder = tmp_path / "clips\nx.wav"
    folder.mkdir()
    code = _code([str(folder), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c"), "--dry-run"])
    assert code == f"{tmp_path}/clips[U+000A]x.wav is a folder, not a video or audio file"


def test_folder_input_in_prepare_audio(tmp_path):
    folder = tmp_path / "clips\nx.wav"
    folder.mkdir()
    with pytest.raises(SystemExit) as exc:
        prepare_audio(str(folder), tmp_path / "work")
    assert exc.value.code == f"{tmp_path}/clips[U+000A]x.wav is a folder, not a video or audio file"


def test_cache_folder_that_is_a_file(tmp_path):
    source = tmp_path / "talk.wav"
    source.write_bytes(b"")
    cache = tmp_path / "notes\n.txt"
    cache.write_text("keep me")
    code = _code([str(source), "-o", str(tmp_path / "out"), "--cache", str(cache), "--dry-run"])
    assert code == f"Cannot use cache folder {tmp_path}/notes[U+000A].txt: it is a file, not a folder"


def test_output_folder_that_is_a_file(tmp_path):
    from vfc import pipeline

    out = tmp_path / "out\n.txt"
    out.write_text("keep me")
    with pytest.raises(SystemExit) as exc:
        pipeline._check_out_dir(out)
    assert exc.value.code == f"Cannot write reports to {tmp_path}/out[U+000A].txt: it is a file, not a folder"


def test_output_folder_write_error(tmp_path):
    from vfc import pipeline

    exc = pipeline._out_dir_error(tmp_path / "o\nut", OSError(errno.EACCES, "Permission denied"))
    assert exc.code == f"Cannot write reports to {tmp_path}/o[U+000A]ut: Permission denied"


def test_cache_write_warning(monkeypatch, tmp_path, capsys):
    cache = DiskCache(tmp_path / "ca\nche")

    def fail(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(cache, "_set", fail)
    cache.set("transcript", "k", {"text": ""})
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert f"{tmp_path}/ca[U+000A]che: No space left on device." in err


def test_report_line(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "run", lambda *a, **k: {"input": "clip.mp4", "claims": []})
    out = tmp_path / "rep\nort"
    cli.main(["clip.mp4", "-o", str(out), "--cache", str(tmp_path / "c")])
    printed = capsys.readouterr().out
    assert f"Report: {tmp_path}/rep[U+000A]ort/report.html (also report.md and report.json)\n" in printed


def test_unicode_line_and_paragraph_separators_in_a_path(tmp_path):
    # U+2028 and U+2029 end a line for str.splitlines, editors and log
    # viewers, and most terminals print them as nothing at all.
    with pytest.raises(SystemExit) as exc:
        prepare_audio(str(tmp_path / "talk fake .wav"), tmp_path / "work")
    assert exc.value.code == f"file not found: {tmp_path}/talk[U+2028]fake[U+2029].wav"


def test_unicode_line_separator_in_the_dry_run_model_name(monkeypatch, tmp_path, capsys):
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    cli.main(["https://youtu.be/abc", "--dry-run", "--model", "gpt x", "--cache", str(tmp_path / "c")])
    assert "claim model: gpt[U+2028]x (needs" in capsys.readouterr().out

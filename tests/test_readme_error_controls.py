"""README.md: bidi and terminal controls show as [U+XXXX] in error messages too."""

import pytest

from vfc import cli

RLO = "‮"


def _main_error(argv):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    return str(exc.value.code)


def test_missing_input_file_shows_controls(tmp_path):
    missing = tmp_path / ("invoice" + RLO + "fdp.exe")
    message = _main_error([str(missing), "--cache", str(tmp_path / "c"), "--dry-run"])
    assert message == f"file not found: {tmp_path}/invoice[U+202E]fdp.exe"


def test_folder_input_shows_controls(tmp_path):
    folder = tmp_path / ("clips" + RLO + "4pm.wav")
    folder.mkdir()
    message = _main_error([str(folder), "--cache", str(tmp_path / "c"), "--dry-run"])
    assert message == f"{tmp_path}/clips[U+202E]4pm.wav is a folder, not a video or audio file"


def test_cache_folder_error_shows_controls(tmp_path):
    cache = tmp_path / ("cache" + RLO + "\x1b[31m")
    cache.write_text("not a folder")
    message = _main_error(["clip.mp4", "--cache", str(cache), "--dry-run"])
    assert message == (
        f"Cannot use cache folder {tmp_path}/cache[U+202E][U+001B][31m: "
        "it is a file, not a folder"
    )



def test_line_breaks_in_paths_and_model_name_are_shown_but_reports_keep_them(monkeypatch, tmp_path, capsys):
    from pathlib import Path

    from vfc.display import show_controls

    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert (
        "The reports keep tabs and line breaks, but in a file or folder path in vfc's "
        "messages, and in the dry run's model name, they are shown as `[U+0009]`, "
        "`[U+000A]`, `[U+000D]`, `[U+2028]` and `[U+2029]`, so the text stays on one line."
    ) in readme
    missing = tmp_path / "talk\nfake\t.wav"
    message = _main_error([str(missing), "--cache", str(tmp_path / "c"), "--dry-run"])
    assert message == f"file not found: {tmp_path}/talk[U+000A]fake[U+0009].wav"
    for key in ("TAVILY_API_KEY", "BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")
    model = "gpt\r\nx"
    cli.main(["https://youtu.be/abc", "--dry-run", "--model", model, "--cache", str(tmp_path / "c")])
    assert "claim model: gpt[U+000D][U+000A]x" in capsys.readouterr().out
    assert show_controls("a\tb\nc\r") == "a\tb\nc\r"

def test_exit_status_numbers_are_kept(tmp_path):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--max-claims"])
    assert exc.value.code == 2

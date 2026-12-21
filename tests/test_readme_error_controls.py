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


def test_exit_status_numbers_are_kept(tmp_path):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--max-claims"])
    assert exc.value.code == 2

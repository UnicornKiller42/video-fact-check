"""An empty -o or --cache, as from an unset "$OUT", is refused, not read as ".".

Path("") is the current folder, so `vfc talk.mp4 -o "$OUT"` with OUT unset
replaced a report.md of the user's own there, and `--cache "$CACHE"` filled
the current folder with "llm", "page", "search" and "transcript" folders.
"""

import pytest

import vfc.cli as cli


def _no_run(*args, **kwargs):
    raise AssertionError("the run must not start")


@pytest.mark.parametrize("value", ["", "   "])
@pytest.mark.parametrize("flag", ["-o", "--cache"])
@pytest.mark.parametrize("dry_run", [True, False])
def test_empty_folder_option_is_refused(tmp_path, monkeypatch, flag, value, dry_run):
    monkeypatch.setattr(cli, "run", _no_run)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "report.md").write_text("my own notes")
    source = tmp_path / "talk.mp3"
    source.write_bytes(b"audio")
    args = {"-o": str(tmp_path / "out"), "--cache": str(tmp_path / "cache")}
    args[flag] = value
    argv = [str(source), "-o", args["-o"], "--cache", args["--cache"]]
    with pytest.raises(SystemExit) as exc:
        cli.main(argv + (["--dry-run"] if dry_run else []))
    assert str(exc.value).startswith(f"No folder given for {flag}:")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["report.md", "talk.mp3"]
    assert (tmp_path / "report.md").read_text() == "my own notes"

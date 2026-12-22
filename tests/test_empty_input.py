import pytest

from vfc.cli import main


# An empty input, as from `vfc "$URL"` with URL unset, was read as the
# current folder: the run stopped with " is a folder, not a video or audio
# file", naming no file. A blank one said "file not found: " and nothing more.
@pytest.mark.parametrize("value", ["", "   "])
@pytest.mark.parametrize("dry_run", [True, False])
def test_empty_input_says_no_input_was_given(tmp_path, monkeypatch, capsys, value, dry_run):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.chdir(tmp_path)
    args = [value, "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "cache")]
    with pytest.raises(SystemExit) as exc:
        main(args + (["--dry-run"] if dry_run else []))
    assert str(exc.value) == "No input given: pass a video URL or a video or audio file."
    assert "Estimated" not in capsys.readouterr().out
    assert not (tmp_path / "out").exists()

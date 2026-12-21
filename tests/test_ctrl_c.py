"""Ctrl-C ends a run with one line and exit status 130, not a traceback."""

import pytest

import vfc.cli as cli


def _interrupted(*args, **kwargs):
    raise KeyboardInterrupt


def test_ctrl_c_is_one_line_exit_130(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "run", _interrupted)
    with pytest.raises(SystemExit) as info:
        cli.main(["clip.mp4", "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c")])
    # 128 + SIGINT, as shells report a command stopped by Ctrl-C.
    assert info.value.code == 130
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "Stopped by Ctrl-C."

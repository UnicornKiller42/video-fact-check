"""With no stdout at all, as under pythonw.exe on Windows, vfc still ends with 0.

Python sets sys.stdout to None there. print() then writes nowhere, but the
flush before exit raised AttributeError: --help and --version ended with a
traceback and status 1, and so did a finished run after its reports were
written.
"""

import sys

import pytest

import vfc.cli as cli


@pytest.mark.parametrize("option", ["--version", "--help"])
def test_help_and_version_without_stdout(option, monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    with pytest.raises(SystemExit) as exc:
        cli.main([option])
    assert exc.value.code in (0, None)


def test_finished_run_without_stdout(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(cli, "run", lambda *args, **kwargs: {"claims": []})
    source = tmp_path / "talk.mp3"
    source.write_bytes(b"audio")
    cli.main([str(source), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "cache")])

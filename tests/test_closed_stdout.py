import os
import subprocess
import sys
from pathlib import Path

import pytest

import vfc.cli as cli

SRC = Path(__file__).resolve().parent.parent / "src"


def _run_into_closed_pipe(args, tmp_path):
    """Run vfc with stdout a pipe whose reader has gone, as `vfc ... | head -1`."""
    read_end, write_end = os.pipe()
    os.close(read_end)
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "TAVILY_API_KEY", "BRAVE_API_KEY")
    }
    env["PYTHONPATH"] = str(SRC)
    env["VFC_ALLOW_DDG"] = "1"
    try:
        return subprocess.run(
            [sys.executable, "-c", "from vfc.cli import main; main()", *args],
            stdout=write_end,
            stderr=subprocess.PIPE,
            env=env,
            cwd=tmp_path,
            timeout=60,
        )
    finally:
        os.close(write_end)


def test_dry_run_into_closed_pipe_ends_quietly(tmp_path):
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    result = _run_into_closed_pipe(
        [str(source), "--dry-run", "--cache", str(tmp_path / "cache")], tmp_path
    )
    err = result.stderr.decode()
    assert "BrokenPipeError" not in err
    assert "Traceback" not in err
    assert err == ""
    assert result.returncode == 0


class _ClosedPipe:
    encoding = "utf-8"

    def write(self, text):
        raise BrokenPipeError(32, "Broken pipe")

    def flush(self):
        raise BrokenPipeError(32, "Broken pipe")


def test_summary_into_closed_pipe_keeps_the_run(monkeypatch, tmp_path):
    report = {"claims": [], "skipped_claims": []}
    monkeypatch.setattr(cli, "run", lambda *args, **kwargs: report)
    monkeypatch.setattr(sys, "stdout", _ClosedPipe())
    # Reports are written by then; a reader that stopped early is no failure.
    cli.main([str(tmp_path / "talk.mp3"), "-o", str(tmp_path / "out")])

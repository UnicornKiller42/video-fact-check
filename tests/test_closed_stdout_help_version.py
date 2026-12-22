"""--help and --version into a pipe whose reader has gone end with status 0."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.mark.parametrize("option", ["--version", "--help"])
def test_help_and_version_into_closed_pipe_end_quietly(option, tmp_path):
    # `vfc --version | true`: the reader is gone before vfc writes.
    read_end, write_end = os.pipe()
    os.close(read_end)
    env = dict(os.environ, PYTHONPATH=str(SRC), PYTHONDONTWRITEBYTECODE="1")
    try:
        result = subprocess.run(
            [sys.executable, "-c", "from vfc.cli import main; main()", option],
            stdout=write_end,
            stderr=subprocess.PIPE,
            env=env,
            cwd=tmp_path,
            timeout=60,
        )
    finally:
        os.close(write_end)
    err = result.stderr.decode()
    assert "BrokenPipeError" not in err
    assert err == ""
    assert result.returncode == 0

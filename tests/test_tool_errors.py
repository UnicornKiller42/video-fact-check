import os
import subprocess
import sys
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod

SRC = Path(__file__).resolve().parent.parent / "src"


def _missing(cmd, check, capture_output, stdin=None):
    raise FileNotFoundError(2, "No such file or directory", cmd[0])


def _failing(cmd, check, capture_output, stdin=None):
    stderr = "\n".join(f"line {n}" for n in range(1, 9)).encode()
    raise subprocess.CalledProcessError(1, cmd, output=b"", stderr=stderr)


@pytest.mark.parametrize(
    "call, tool",
    [
        (lambda tmp: transcribe_mod.download_audio("https://youtu.be/x", tmp), "yt-dlp"),
        (lambda tmp: transcribe_mod.extract_audio(tmp / "a.mp4", tmp / "a.wav"), "ffmpeg"),
    ],
)
def test_missing_tool_is_a_clear_message(monkeypatch, tmp_path, call, tool):
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _missing)
    with pytest.raises(SystemExit) as info:
        call(tmp_path)
    assert str(info.value.code) == (
        f"{tool} is not installed or not on PATH. Install it and run vfc again."
    )


def test_failed_tool_shows_last_five_stderr_lines(monkeypatch, tmp_path):
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _failing)
    with pytest.raises(SystemExit) as info:
        transcribe_mod.extract_audio(tmp_path / "a.mp4", tmp_path / "a.wav")
    message = str(info.value.code)
    assert message.startswith("ffmpeg failed:")
    assert message.splitlines()[1:] == [f"line {n}" for n in range(4, 9)]


def test_cli_prints_tool_error_without_traceback(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _missing)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    with pytest.raises(SystemExit) as info:
        cli.main([str(clip), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c")])
    assert info.value.code.startswith("ffmpeg is not installed or not on PATH.")


def test_missing_ffmpeg_end_to_end_has_no_traceback(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    empty_bin = tmp_path / "bin"
    empty_bin.mkdir()
    env = {
        "PATH": str(empty_bin),
        "PYTHONPATH": str(SRC),
        "ANTHROPIC_API_KEY": "unused",
        "TAVILY_API_KEY": "unused",
        "HOME": str(tmp_path),
    }
    proc = subprocess.run(
        [sys.executable, "-c", "from vfc.cli import main; main()", str(clip),
         "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c")],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
    )
    assert proc.returncode == 1
    assert proc.stderr.strip() == (
        "ffmpeg is not installed or not on PATH. Install it and run vfc again."
    )

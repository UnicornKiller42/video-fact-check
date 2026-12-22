"""A local file named "-" reaches ffmpeg and ffprobe as a file, not stdin."""

import shutil
import subprocess
from pathlib import Path

import pytest

import vfc.transcribe as transcribe_mod


def _input_of(cmd):
    return cmd[cmd.index("-i") + 1]


# "-i -" makes ffmpeg and ffprobe read stdin, so a file named "-" was never
# opened: the run hung on a terminal or read whatever was piped in.
def test_dash_name_is_not_stdin():
    assert transcribe_mod.ffmpeg_input(Path("-")) == "file:-"


def test_extract_audio_and_ffprobe_open_the_dash_file(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmd, check, capture_output, stdin=None):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"3.0\n", stderr=b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    monkeypatch.chdir(tmp_path)
    source = Path("-")
    source.write_bytes(b"x")
    assert transcribe_mod.media_duration(source) == 3.0
    transcribe_mod.prepare_audio("-", tmp_path / "work")
    assert [_input_of(cmd) for cmd in calls] == ["file:-", "file:-"]


@pytest.mark.skipif(shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None,
                    reason="needs ffmpeg and ffprobe")
def test_real_ffprobe_reads_a_file_named_dash(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1", "-f", "wav", "file:-"],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    )
    assert transcribe_mod.media_duration(Path("-")) == pytest.approx(1.0, abs=0.05)

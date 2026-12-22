"""ffmpeg must not read vfc's stdin as keys.

Without -nostdin, ffmpeg reads stdin while it converts and takes each
character as a command. In `while read f; do vfc "$f"; done < list.txt` it
ate the next file names, and a "q" in them stopped the conversion early, so
only part of the audio was transcribed.
"""

import shutil
import subprocess
import sys
import wave
from pathlib import Path

import pytest

import vfc.transcribe as transcribe_mod


def _ffmpeg_calls(monkeypatch):
    calls = []

    def fake_run(cmd, check, capture_output, stdin=None):
        calls.append(cmd)
        if cmd[0] == "ffmpeg":
            with wave.open(cmd[-1], "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(16000)
                out.writeframes(b"\0\0" * 160)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    return calls


def test_every_ffmpeg_call_ignores_stdin(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(transcribe_mod, "_whisper_request", lambda chunk: {"text": "hi"})
    calls = _ffmpeg_calls(monkeypatch)
    source = tmp_path / "talk.mp4"
    source.write_bytes(b"x")
    transcribe_mod.extract_audio(source, tmp_path / "out" / "audio.wav")
    transcribe_mod.transcribe(source)
    ffmpeg = [cmd for cmd in calls if cmd[0] == "ffmpeg"]
    assert len(ffmpeg) == 2
    for cmd in ffmpeg:
        assert "-nostdin" in cmd
        assert cmd.index("-nostdin") < cmd.index("-i")


_CHILD = """
import sys
from pathlib import Path
from vfc.transcribe import extract_audio
extract_audio(Path(sys.argv[1]), Path(sys.argv[2]))
sys.stdout.write(sys.stdin.read())
"""


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_real_ffmpeg_leaves_stdin_alone(tmp_path):
    # Long enough that ffmpeg polls for keys while it converts.
    source = tmp_path / "long.mp3"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "sine=d=1800",
         "-b:a", "32k", str(source)],
        check=True,
        capture_output=True,
    )
    src = str(Path(transcribe_mod.__file__).parents[1])
    rest = "second.mp4\nthird.mp4\n"
    result = subprocess.run(
        [sys.executable, "-c", _CHILD, str(source), str(tmp_path / "audio.wav")],
        input=rest.encode(),
        capture_output=True,
        check=True,
        env={
            "PYTHONPATH": src,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PATH": str(Path(shutil.which("ffmpeg")).parent),
        },
    )
    assert result.stdout.decode() == rest

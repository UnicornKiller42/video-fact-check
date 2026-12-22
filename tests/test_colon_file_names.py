"""Local files whose names hold a colon reach ffmpeg as plain files."""

import shutil
import subprocess
from pathlib import Path

import pytest

import vfc.transcribe as transcribe_mod


def _capture(monkeypatch, stdout=b""):
    calls = []

    def fake_run(cmd, check, capture_output, stdin=None):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr=b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    return calls


def _input_of(cmd):
    return cmd[cmd.index("-i") + 1]


def test_colon_name_gets_file_prefix():
    assert transcribe_mod.ffmpeg_input(Path("talk: part 1.mp4")) == "file:talk: part 1.mp4"


@pytest.mark.parametrize("name", ["clip.mp4", "my clip.MOV", "-report", "audio.weird.ext"])
def test_names_without_colon_are_unchanged(name):
    assert transcribe_mod.ffmpeg_input(Path(name)) == name


def test_extract_audio_and_ffprobe_pass_the_prefixed_name(monkeypatch, tmp_path):
    source = tmp_path / "talk: part 1.mp4"
    calls = _capture(monkeypatch, stdout=b"12.5\n")
    assert transcribe_mod.media_duration(source) == 12.5
    transcribe_mod.extract_audio(source, tmp_path / "out" / "audio.wav")
    assert [_input_of(cmd) for cmd in calls] == ["file:" + str(source)] * 2


def test_colon_wav_is_chunked_with_the_prefix(monkeypatch, tmp_path):
    # prepare_audio copies a colon .wav through ffmpeg (see
    # test_review_fixes.py); transcribe still prefixes one it is given.
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    source = tmp_path / "talk: part 1.wav"
    source.write_bytes(b"RIFF")

    calls = []

    def fake_run(cmd, check, capture_output, stdin=None):
        calls.append(cmd)
        import wave

        with wave.open(cmd[-1], "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(16000)
            out.writeframes(b"\0\0" * 160)

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    monkeypatch.setattr(transcribe_mod, "_whisper_request", lambda chunk: {"text": "hi"})
    assert transcribe_mod.transcribe(source)["text"] == "hi"
    assert _input_of(calls[0]) == "file:" + str(source)


@pytest.mark.skipif(shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None,
                    reason="needs ffmpeg and ffprobe")
def test_real_ffprobe_reads_a_colon_name(tmp_path):
    source = tmp_path / "talk: part 1.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1", "file:" + str(source)],
        check=True,
        capture_output=True,
    )
    assert transcribe_mod.media_duration(source) == pytest.approx(1.0, abs=0.05)

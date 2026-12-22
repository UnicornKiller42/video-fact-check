import subprocess
from pathlib import Path

import pytest

import vfc.transcribe as transcribe_mod

LIVE = "https://www.youtube.com/watch?v=LIVE1"
DONE = "https://www.youtube.com/watch?v=PAST1"


def _fake_yt_dlp(live_urls):
    """yt-dlp that records a live stream until it ends unless filtered out."""

    def fake_run(cmd, check, capture_output, stdin=None):
        assert cmd[0] == "yt-dlp"
        url = cmd[-1]
        if url in live_urls:
            if "--match-filter" in cmd and cmd[cmd.index("--match-filter") + 1] == "!is_live":
                out = f"[download] Live now does not pass filter (!is_live), skipping ..\n"
                return subprocess.CompletedProcess(cmd, 0, out.encode(), b"")
            raise AssertionError("yt-dlp would record the stream until it ends")
        (Path(cmd[cmd.index("-o") + 1]).parent / "audio.wav").write_text(url)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    return fake_run


def test_live_stream_stops_in_one_line(monkeypatch, tmp_path):
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _fake_yt_dlp({LIVE}))
    with pytest.raises(SystemExit) as info:
        transcribe_mod.download_audio(LIVE, tmp_path)
    message = str(info.value)
    assert "live stream" in message
    assert LIVE in message


def test_ended_stream_or_video_still_downloads(monkeypatch, tmp_path):
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _fake_yt_dlp({LIVE}))
    assert transcribe_mod.download_audio(DONE, tmp_path).read_text() == DONE


def test_no_file_for_another_reason_keeps_the_old_message(monkeypatch, tmp_path):
    monkeypatch.setattr(
        transcribe_mod.subprocess,
        "run",
        lambda cmd, check, capture_output, stdin=None: subprocess.CompletedProcess(cmd, 0, b"", b""),
    )
    with pytest.raises(SystemExit, match="did not produce an audio file"):
        transcribe_mod.download_audio(DONE, tmp_path)

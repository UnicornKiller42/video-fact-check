import subprocess
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod

# U+2028 and U+2029 end a line in str.splitlines, editors and log viewers.
# normalize_url drops tabs and line breaks from a link, as urllib does, but
# keeps these two, so a link could put a fake "Report:" line in an error.
FAKE = " Report: vfc-out/report.html "


def test_refused_link_stays_on_one_line(monkeypatch, tmp_path):
    def no_download(source, work):
        raise AssertionError("the link must be refused before any download")

    monkeypatch.setattr(pipeline, "prepare_audio", no_download)
    source = f"https://evil.com\\{FAKE}@youtube.com/watch?v=abc"
    with pytest.raises(SystemExit) as info:
        cli.main([source, "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c"), "--dry-run"])
    code = info.value.code
    assert len(code.splitlines()) == 1
    assert code.endswith(
        ": https://evil.com\\[U+2028]Report: vfc-out/report.html[U+2029]@youtube.com/watch?v=abc"
    )


def test_live_stream_link_stays_on_one_line(monkeypatch, tmp_path):
    url = f"https://www.youtube.com/watch?v=LIVE1{FAKE}"

    def fake_run(cmd, check, capture_output, stdin=None):
        assert cmd[0] == "yt-dlp" and cmd[-1] == url
        out = b"[download] Live now does not pass filter (!is_live), skipping ..\n"
        return subprocess.CompletedProcess(cmd, 0, out, b"")

    monkeypatch.setattr(transcribe_mod, "warn_if_old_yt_dlp", lambda: None)
    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    with pytest.raises(SystemExit) as info:
        transcribe_mod.download_audio(url, tmp_path)
    message = str(info.value)
    assert len(message.splitlines()) == 1
    assert message.startswith(
        "https://www.youtube.com/watch?v=LIVE1[U+2028]Report: vfc-out/report.html[U+2029] is a live stream"
    )

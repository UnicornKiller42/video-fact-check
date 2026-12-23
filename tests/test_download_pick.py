import subprocess
from pathlib import Path

import vfc.transcribe as transcribe_mod


def _fake_download(monkeypatch, names):
    def fake_run(cmd, check, capture_output, stdin=None):
        out = Path(cmd[cmd.index("-o") + 1]).parent
        for name in names:
            (out / name).write_text("x")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)


def test_download_prefers_audio_wav_over_other_leftovers(monkeypatch, tmp_path):
    # audio.info.json and audio.m4a sort before audio.wav.
    _fake_download(
        monkeypatch,
        ["audio.info.json", "audio.m4a", "audio.wav", "audio.webp", "audio.wav.part"],
    )
    wav = transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    assert wav == tmp_path / "audio.wav"


def test_download_without_wav_skips_leftovers(monkeypatch, tmp_path):
    _fake_download(
        monkeypatch,
        ["audio.info.json", "audio.jpg", "audio.m4a.part", "audio.temp.m4a", "audio.webm"],
    )
    converted = []
    monkeypatch.setattr(
        transcribe_mod, "extract_audio", lambda src, dest: converted.append(src.name)
    )
    wav = transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    assert converted == ["audio.webm"]
    assert wav == tmp_path / "audio.wav"


def test_download_with_only_leftovers_still_fails(monkeypatch, tmp_path):
    _fake_download(monkeypatch, ["audio.info.json", "audio.png", "audio.m4a.ytdl"])
    try:
        transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    except SystemExit as exc:
        assert "did not produce an audio file" in str(exc)
    else:
        raise AssertionError("expected SystemExit")


def test_download_with_only_a_trailing_dot_name_fails_cleanly(monkeypatch, tmp_path):
    # Path("audio.").suffixes is [] before Python 3.14, which used to raise IndexError.
    _fake_download(monkeypatch, ["audio."])
    try:
        transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    except SystemExit as exc:
        assert str(exc) == "yt-dlp did not produce an audio file"
    else:
        raise AssertionError("expected SystemExit")

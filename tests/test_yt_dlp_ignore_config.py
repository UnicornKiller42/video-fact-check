import subprocess
from pathlib import Path

import vfc.transcribe as transcribe_mod


def test_download_ignores_the_users_yt_dlp_config(monkeypatch, tmp_path):
    # A config with --write-info-json would leave audio.info.json beside
    # audio.wav, and the audio.* glob would pick the JSON file.
    cmds = []

    def fake_run(cmd, check, capture_output, stdin=None):
        cmds.append(cmd)
        out = Path(cmd[cmd.index("-o") + 1]).parent
        (out / "audio.wav").write_text("wav")
        if "--ignore-config" not in cmd:
            (out / "audio.info.json").write_text("{}")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    wav = transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    assert wav.name == "audio.wav"
    assert cmds[0][:2] == ["yt-dlp", "--ignore-config"]
    assert cmds[0][-1] == "https://youtu.be/x"


def test_readme_says_the_yt_dlp_config_is_not_read():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text()
    assert "`--ignore-config`, so your yt-dlp config file is not read" in readme

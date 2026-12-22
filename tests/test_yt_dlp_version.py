import subprocess
from pathlib import Path

import pytest

import vfc.transcribe as transcribe_mod


@pytest.fixture
def fake_yt_dlp(monkeypatch):
    """Turn the version check back on and fake yt-dlp with a given --version."""
    monkeypatch.setattr(transcribe_mod, "_yt_dlp_checked", False)
    cmds = []

    def install(version_output):
        def fake_run(cmd, check, capture_output, timeout=None, stdin=None):
            cmds.append(cmd)
            if cmd == ["yt-dlp", "--version"]:
                assert timeout is not None and timeout <= 30
                if isinstance(version_output, BaseException):
                    raise version_output
                return subprocess.CompletedProcess(cmd, 0, stdout=version_output, stderr=b"")
            (Path(cmd[cmd.index("-o") + 1]).parent / "audio.wav").write_text("x")
            return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

        monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
        return cmds

    return install


def test_old_yt_dlp_warns_once_and_still_downloads(fake_yt_dlp, tmp_path, capsys):
    cmds = fake_yt_dlp(b"2024.12.23\n")
    transcribe_mod.download_audio("https://youtu.be/x", tmp_path / "a")
    transcribe_mod.download_audio("https://youtu.be/y", tmp_path / "b")
    err = capsys.readouterr().err
    assert err.count("warning:") == 1
    assert "yt-dlp 2024.12.23 is older than 2026.07.04" in err
    assert "pip install -U yt-dlp" in err
    assert [cmd[1] for cmd in cmds].count("--version") == 1
    assert len(cmds) == 3
    assert (tmp_path / "b" / "audio.wav").exists()


@pytest.mark.parametrize("output", [b"2026.07.04\n", b"2026.11.30\n", b"2027.1.2\n"])
def test_current_yt_dlp_is_quiet(fake_yt_dlp, tmp_path, capsys, output):
    fake_yt_dlp(output)
    transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    assert capsys.readouterr().err == ""


def test_nightly_versions_compare_by_date(fake_yt_dlp, tmp_path, capsys):
    fake_yt_dlp(b"2026.07.04.123456\n")
    transcribe_mod.download_audio("https://youtu.be/x", tmp_path / "a")
    assert capsys.readouterr().err == ""

    fake_yt_dlp(b"2026.07.03.235959\n")
    transcribe_mod._yt_dlp_checked = False
    transcribe_mod.download_audio("https://youtu.be/x", tmp_path / "b")
    assert "yt-dlp 2026.07.03 is older than 2026.07.04" in capsys.readouterr().err


@pytest.mark.parametrize(
    "output",
    [
        b"",
        b"unknown\n",
        b"\xff\xfe garbage",
        FileNotFoundError(2, "No such file or directory", "yt-dlp"),
        subprocess.CalledProcessError(2, ["yt-dlp", "--version"]),
        subprocess.TimeoutExpired(["yt-dlp", "--version"], 15),
    ],
)
def test_unreadable_version_is_skipped_silently(fake_yt_dlp, tmp_path, capsys, output):
    fake_yt_dlp(output)
    transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    assert capsys.readouterr().err == ""
    assert (tmp_path / "audio.wav").exists()


def test_warning_shows_only_the_parsed_version(fake_yt_dlp, tmp_path, capsys):
    fake_yt_dlp(b"2024.3.5\nDeprecated Feature: something long\n\x1b[0mextra line\n")
    transcribe_mod.download_audio("https://youtu.be/x", tmp_path)
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert "warning: yt-dlp 2024.03.05 is older than 2026.07.04" in err
    assert "Deprecated" not in err
    assert "extra line" not in err
    assert "\x1b" not in err


def test_minimum_matches_pyproject_floor():
    pyproject = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text()
    assert '"yt-dlp>=2026.7.4"' in pyproject
    assert transcribe_mod.yt_dlp_version(transcribe_mod.YT_DLP_MIN_VERSION) == (2026, 7, 4)

"""A path with a line break that ffmpeg or ffprobe echoes stays on one line."""

import subprocess

import pytest

import vfc.transcribe as transcribe_mod


def _echoing(cmd, check, capture_output, stdin=None):
    # As ffmpeg and ffprobe do: the input, as given after -i, then the error.
    given = cmd[cmd.index("-i") + 1]
    stderr = f"{given}: Invalid data found when processing input\n".encode()
    raise subprocess.CalledProcessError(1, cmd, output=b"", stderr=stderr)


@pytest.mark.parametrize("brk", ["\n", "\r", "\r\n", " ", " "])
def test_ffmpeg_echoed_path_stays_on_one_line(monkeypatch, tmp_path, brk):
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _echoing)
    source = tmp_path / f"talk{brk}fake.wav"
    with pytest.raises(SystemExit) as info:
        transcribe_mod.extract_audio(source, tmp_path / "a.wav")
    shown = "".join(f"[U+{ord(c):04X}]" for c in brk)
    assert str(info.value.code).splitlines() == [
        "ffmpeg failed:",
        f"{tmp_path}/talk{shown}fake.wav: Invalid data found when processing input",
    ]


def test_ffprobe_echoed_path_with_file_prefix_stays_on_one_line(monkeypatch, tmp_path):
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _echoing)
    source = tmp_path / "part: 1\nfake.wav"
    cmd = ["ffprobe", "-v", "error", "-i", transcribe_mod.ffmpeg_input(source)]
    with pytest.raises(SystemExit) as info:
        transcribe_mod.run_tool(cmd)
    assert str(info.value.code).splitlines() == [
        "ffprobe failed:",
        f"file:{tmp_path}/part: 1[U+000A]fake.wav: Invalid data found when processing input",
    ]


def test_stderr_line_breaks_outside_paths_are_kept(monkeypatch, tmp_path):
    def failing(cmd, check, capture_output, stdin=None):
        raise subprocess.CalledProcessError(1, cmd, output=b"", stderr=b"first\nsecond\n")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", failing)
    with pytest.raises(SystemExit) as info:
        transcribe_mod.extract_audio(tmp_path / "a\nb.wav", tmp_path / "a.wav")
    assert str(info.value.code).splitlines() == ["ffmpeg failed:", "first", "second"]


@pytest.mark.parametrize("brk", ["\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85"])
def test_other_line_breaks_in_echoed_path_stay_on_one_line(monkeypatch, tmp_path, brk):
    # str.splitlines also ends a line at these: vertical tab, form feed, the
    # file, group and record separators, and NEL.
    monkeypatch.setattr(transcribe_mod.subprocess, "run", _echoing)
    source = tmp_path / f"talk{brk}fake.wav"
    with pytest.raises(SystemExit) as info:
        transcribe_mod.extract_audio(source, tmp_path / "a.wav")
    assert str(info.value.code).splitlines() == [
        "ffmpeg failed:",
        f"{tmp_path}/talk[U+{ord(brk):04X}]fake.wav: Invalid data found when processing input",
    ]

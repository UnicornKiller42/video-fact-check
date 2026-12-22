"""No tool vfc runs may read vfc's stdin.

-nostdin keeps ffmpeg off it, but ffprobe and yt-dlp were started with the
same stdin as vfc. In `while read f; do vfc "$f"; done < list.txt` any of them
could read the next file names. None of them needs stdin: vfc passes files
and links as arguments, and a file named "-" as "file:-". So every tool now
gets an empty stdin.
"""

import subprocess
import sys
from pathlib import Path

import vfc.transcribe as transcribe_mod


def test_run_tool_gives_the_tool_no_stdin(monkeypatch):
    seen = []

    def fake_run(cmd, check, capture_output, stdin=None):
        seen.append(stdin)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"12.5\n", stderr=b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    transcribe_mod.media_duration(Path("talk.mp4"))
    assert seen == [subprocess.DEVNULL]


def test_yt_dlp_version_check_gives_it_no_stdin(monkeypatch):
    seen = []

    def fake_run(cmd, check, capture_output, timeout=None, stdin=None):
        seen.append(stdin)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"2099.01.01\n", stderr=b"")

    monkeypatch.setattr(transcribe_mod, "_yt_dlp_checked", False)
    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    transcribe_mod.warn_if_old_yt_dlp()
    assert seen == [subprocess.DEVNULL]


_CHILD = """
import sys
from vfc.transcribe import run_tool
got = run_tool([sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"])
sys.stdout.write("tool read: " + repr(got) + "\\n")
sys.stdout.write(sys.stdin.read())
"""


def test_a_real_child_tool_leaves_the_rest_of_stdin_alone():
    src = str(Path(transcribe_mod.__file__).parents[1])
    rest = "second.mp4\nthird.mp4\n"
    result = subprocess.run(
        [sys.executable, "-c", _CHILD],
        input=rest.encode(),
        capture_output=True,
        check=True,
        env={"PYTHONPATH": src, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.stdout.decode() == "tool read: ''\n" + rest

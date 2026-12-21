"""Without faster-whisper, vfc names a pip command that installs it.

The message used to say pip install 'video-fact-check[local]', but vfc is
installed from its source folder, so that name sent pip to PyPI.
"""

import builtins
import re
from pathlib import Path

import pytest

from vfc import transcribe

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def _no_faster_whisper(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "faster_whisper":
            raise ImportError("No module named 'faster_whisper'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_message_names_the_package_not_the_project(monkeypatch):
    _no_faster_whisper(monkeypatch)
    with pytest.raises(SystemExit) as caught:
        transcribe._faster_whisper(Path("clip.wav"))
    message = str(caught.value.code)
    assert "video-fact-check[" not in message
    assert "pip install 'faster-whisper>=1.0.3'" in message


def test_requirement_matches_the_local_extra():
    text = PYPROJECT.read_text(encoding="utf-8")
    match = re.search(r"^local = \[\"([^\"]+)\"\]", text, re.MULTILINE)
    assert match is not None
    assert match.group(1) == transcribe.FASTER_WHISPER_REQUIREMENT

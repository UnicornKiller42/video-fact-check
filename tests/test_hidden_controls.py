import json
import subprocess
import urllib.error

import pytest

import vfc.transcribe as transcribe_mod
from vfc.display import show_controls
from vfc.errors import service_error
from vfc.report import render_html, render_json, render_markdown

RLO = "‮"
DISGUISED = "invoice" + RLO + "fdp.exe"


def _report():
    return {
        "input": "talk" + RLO + "4pm.exe",
        "claims": [
            {
                "text": DISGUISED,
                "transcript_span": "span⁦x⁩",
                "verdict": "supported" + RLO,
                "reasoning": "why\x1b[31m",
                "start": 1.0,
                "end": 2.0,
                "evidence": [
                    {"url": "https://a.org/" + RLO + "x", "title": "Ti" + RLO + "tle", "quote": "q" + RLO},
                    {"url": "ftp://b" + RLO, "title": "", "quote": "q"},
                ],
            }
        ],
        "skipped_claims": [{"text": "left" + RLO, "reason": "no_quote"}],
    }


def test_show_controls_names_bidi_and_terminal_controls():
    assert show_controls(DISGUISED) == "invoice[U+202E]fdp.exe"
    assert show_controls("‪⁦⁩\x1b\x7f\x9b") == (
        "[U+202A][U+2066][U+2069][U+001B][U+007F][U+009B]"
    )
    assert show_controls("tab\tline\nعربى עברית 東京") == "tab\tline\nعربى עברית 東京"


def test_html_report_shows_controls():
    page = render_html(_report())
    for ch in (RLO, "⁦", "⁩", "\x1b"):
        assert ch not in page.split('href="')[0] + "".join(
            part.split('"', 1)[1] for part in page.split('href="')[1:]
        )
    assert "invoice[U+202E]fdp.exe" in page
    assert "Ti[U+202E]tle" in page
    assert "talk[U+202E]4pm.exe" in page


def test_markdown_report_shows_controls():
    md = render_markdown(_report())
    for ch in (RLO, "⁦", "⁩", "\x1b"):
        assert ch not in md
    assert "invoice\\[U+202E\\]fdp.exe" in md
    assert "[Ti\\[U+202E\\]tle](<https://a.org/%E2%80%AEx>)" in md
    assert "`ftp://b[U+202E]`" in md
    assert "Input: `talk[U+202E]4pm.exe`" in md


def test_entities_for_controls_stay_text():
    report = _report()
    report["claims"][0]["text"] = "a&#x202E;b&#8238;c"
    assert "a&amp;#x202E;b&amp;#8238;c" in render_html(report)
    assert "a\\&\\#x202E;b\\&\\#8238;c" in render_markdown(report)


def test_json_report_stays_raw():
    data = render_json(_report())
    assert data["claims"][0]["text"] == DISGUISED
    assert RLO in json.dumps(data, ensure_ascii=False)


def test_tool_error_shows_controls(monkeypatch, tmp_path):
    def failing(cmd, check, capture_output, stdin=None):
        raise subprocess.CalledProcessError(1, cmd, stderr="ERROR: \x1b]0;pwned\x07title " + RLO + "x")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", failing)
    with pytest.raises(SystemExit) as info:
        transcribe_mod.extract_audio(tmp_path / "a.mp4", tmp_path / "a.wav")
    assert str(info.value.code).splitlines()[1] == "ERROR: [U+001B]]0;pwned[U+0007]title [U+202E]x"


def test_service_error_shows_controls():
    exc = urllib.error.HTTPError("https://x", 502, "Bad\x1b[2J" + RLO, {}, None)
    assert str(service_error("Brave search", exc)) == (
        "The Brave search request failed: HTTP 502 Bad[U+001B][2J[U+202E]"
    )

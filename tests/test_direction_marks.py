"""The invisible direction marks U+200E, U+200F and U+061C show as [U+XXXX] in
vfc's messages, while the reports keep them for Arabic and Hebrew text."""

import subprocess
import urllib.error
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.transcribe as transcribe_mod
from vfc.display import show_controls, show_message
from vfc.errors import service_error
from vfc.report import render_html, render_json, render_markdown

LRM, RLM, ALM = "‎", "‏", "؜"
ZWNJ, ZWJ = "‌", "‍"


def test_show_message_names_the_direction_marks():
    assert show_message("a" + LRM + "b" + RLM + "c" + ALM + "d") == "a[U+200E]b[U+200F]c[U+061C]d"
    # Everything show_controls names is named here too.
    assert show_message("x‮\x1b") == "x[U+202E][U+001B]"


def test_joiners_and_scripts_are_kept_in_messages():
    # Persian, Indic scripts and emoji need the zero-width joiners to spell
    # a word; they do not reorder the text around them.
    text = "می" + ZWNJ + "خواهم क्" + ZWJ + "ष 👩" + ZWJ + "💻 עברית"
    assert show_message(text) == text


def test_missing_input_file_shows_marks(tmp_path):
    with pytest.raises(SystemExit) as exc:
        cli.main([str(tmp_path / ("talk" + RLM + ".wav")), "--cache", str(tmp_path / "c"), "--dry-run"])
    assert exc.value.code == f"file not found: {tmp_path}/talk[U+200F].wav"


def test_dry_run_model_name_shows_marks(monkeypatch, tmp_path, capsys):
    for key in ("TAVILY_API_KEY", "BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")
    cli.main(["https://youtu.be/abc", "--dry-run", "--model", "gpt" + ALM + "x" + LRM, "--cache", str(tmp_path / "c")])
    assert "claim model: gpt[U+061C]x[U+200E]" in capsys.readouterr().out


def test_tool_and_service_errors_show_marks(monkeypatch, tmp_path):
    def failing(cmd, check, capture_output, stdin=None):
        raise subprocess.CalledProcessError(1, cmd, stderr="ERROR: name" + RLM + "x")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", failing)
    with pytest.raises(SystemExit) as info:
        transcribe_mod.extract_audio(tmp_path / "a.mp4", tmp_path / "a.wav")
    assert str(info.value.code).splitlines()[1] == "ERROR: name[U+200F]x"
    exc = urllib.error.HTTPError("https://x", 502, "Bad" + LRM, {}, None)
    assert str(service_error("Brave search", exc)) == "The Brave search request failed: HTTP 502 Bad[U+200E]"


def test_reports_keep_the_marks():
    hebrew = "המחיר" + RLM + " 5%"
    arabic = "السعر" + ALM + " 5%"
    report = {
        "input": "talk.wav",
        "claims": [
            {
                "text": hebrew,
                "transcript_span": arabic,
                "verdict": "supported",
                "reasoning": "x" + LRM,
                "start": 1.0,
                "end": 2.0,
                "evidence": [{"url": "https://a.org/x", "title": "T" + RLM, "quote": arabic}],
            }
        ],
    }
    assert show_controls(hebrew + arabic) == hebrew + arabic
    page = render_html(report)
    md = render_markdown(report)
    for text in (page, md):
        assert "[U+200" not in text and "[U+061C]" not in text
        assert RLM in text and ALM in text and LRM in text
    assert render_json(report)["claims"][0]["text"] == hebrew


def test_readme_names_the_direction_marks():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert (
        "The invisible direction marks U+200E, U+200F and U+061C, which Arabic and Hebrew "
        "text uses, stay as they are in the reports, but in vfc's messages they are shown "
        "as `[U+200E]`, `[U+200F]` and `[U+061C]`."
    ) in readme

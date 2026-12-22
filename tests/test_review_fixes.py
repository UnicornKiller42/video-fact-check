"""Fixes from the review of the video ID, Markdown, colon .wav, claim
merging and URL dedupe changes."""

import subprocess

import pytest

import vfc.transcribe as transcribe_mod
from vfc.claims import Claim, dedupe_claims
from vfc.report import render_markdown
from vfc.search import normalize_url
from vfc.timestamps import youtube_video_id


# 1. Video ID with a trailing newline


def test_video_id_with_a_trailing_newline_is_rejected():
    assert youtube_video_id("https://www.youtube.com/watch?v=abc%0A") is None
    assert youtube_video_id("https://www.youtube.com/watch?v=abc") == "abc"


def test_report_has_no_link_for_a_newline_video_id():
    report = {
        "input": "https://www.youtube.com/watch?v=abc%0A",
        "claims": [{"text": "c", "start": 1, "end": 2}],
    }
    assert "- Time: 0:01–0:02\n" in render_markdown(report)


# 2 and 3. Quote lines and claim text stay plain text


def _md(text="Claim", quote=None):
    claim = {
        "text": text,
        "transcript_span": "s",
        "start": 1,
        "end": 2,
        "verdict": "supported",
        "confidence": 0.5,
        "evidence": [],
    }
    if quote is not None:
        claim["evidence"] = [{"url": "https://e.test", "quote": quote}]
    return render_markdown({"input": "t.mp3", "claims": [claim]})


@pytest.mark.parametrize(
    "quote, line",
    [
        ("+ 12 percent from last year", r"  > \+ 12 percent from last year"),
        ("- 3 degrees at night", r"  > \- 3 degrees at night"),
        ("1969. That year Apollo landed", r"  > 1969\. That year Apollo landed"),
        ("3) third", r"  > 3\) third"),
        ("# 1 seller", r"  > \# 1 seller"),
        ("= sign", r"  > \= sign"),
        ("    code", "  > code"),
    ],
)
def test_quote_line_does_not_start_a_block(quote, line):
    assert line + "\n" in _md(quote=quote)


@pytest.mark.parametrize("underline", ["=====", "-----"])
def test_quote_line_is_not_a_setext_underline(underline):
    md = _md(quote="Title\n" + underline)
    assert "  > Title\n  > \\" + underline + "\n" in md


def test_quote_digits_in_the_middle_are_left_alone():
    assert "  > In 1969. Then\n" in _md(quote="In 1969. Then")


@pytest.mark.parametrize(
    "text, heading",
    [
        ("Prices rose &lt;5% &copy; AT&T", r"## 1. Prices rose \&lt;5% \&copy; AT\&T"),
        ("Rated 5 out of 5 on site #", r"## 1. Rated 5 out of 5 on site \#"),
        ("~~fake~~ news", r"## 1. \~\~fake\~\~ news"),
    ],
)
def test_entities_hash_and_tilde_are_escaped(text, heading):
    assert heading + "\n" in _md(text=text)


# 4. Local .wav with a colon


def _fake_ffmpeg(monkeypatch):
    calls = []

    def fake_run(cmd, check, capture_output, stdin=None):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    return calls


def test_colon_wav_goes_through_ffmpeg(monkeypatch, tmp_path):
    source = tmp_path / "talk: a.wav"
    source.write_bytes(b"RIFF")
    calls = _fake_ffmpeg(monkeypatch)
    work = tmp_path / "work"
    result = transcribe_mod.prepare_audio(str(source), work)
    assert result == work / "audio.wav"
    assert ":" not in result.name
    assert len(calls) == 1
    assert calls[0][calls[0].index("-i") + 1] == "file:" + str(source)


def test_plain_wav_is_used_as_it_is(monkeypatch, tmp_path):
    source = tmp_path / "talk.wav"
    source.write_bytes(b"RIFF")
    calls = _fake_ffmpeg(monkeypatch)
    assert transcribe_mod.prepare_audio(str(source), tmp_path / "work") == source
    assert calls == []


# 5. Non-English claims


def _claim(text, start=1.0):
    return Claim(text=text, transcript_span=text, start=start, end=start + 2)


@pytest.mark.parametrize(
    "first, second",
    [
        ("القمر يبعد ٣٨٤ ألف كيلومتر عن الأرض", "القمر يبعد ٤٠٠ ألف كيلومتر عن الأرض"),
        ("चाँद पृथ्वी से ३८४ हज़ार किलोमीटर दूर है", "चाँद पृथ्वी से ४०० हज़ार किलोमीटर दूर है"),
        ("月 距離 地球 １９６９ 年", "月 距離 地球 １９７２ 年"),
        ("वैक्सीन सुरक्षित है", "वैक्सीन असुरक्षित है"),
    ],
)
def test_different_non_english_claims_stay_apart(first, second):
    assert len(dedupe_claims([_claim(first), _claim(second, 3.0)])) == 2


def test_repeated_arabic_claim_still_merges():
    text = "القمر يبعد ٣٨٤ ألف كيلومتر عن الأرض"
    assert len(dedupe_claims([_claim(text), _claim(text + ".", 3.0)])) == 1


# 6. Default ports


@pytest.mark.parametrize(
    "url, key",
    [
        ("http://example.com:80/a", "https://example.com/a"),
        ("https://example.com:443/a", "https://example.com/a"),
        ("https://example.com:80/a", "https://example.com:80/a"),
        ("http://example.com:443/a", "https://example.com:443/a"),
    ],
)
def test_default_port_is_stripped_only_for_its_scheme(url, key):
    assert normalize_url(url) == key

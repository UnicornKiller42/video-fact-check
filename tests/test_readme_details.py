"""README.md details that are easy to let drift from the code."""

import json

from vfc.claims import parse_claims
from vfc.report import render_html, render_json, render_markdown, summary_line

TRANSCRIPT = {"text": "In 1969 NASA landed twelve astronauts on the Moon.", "words": []}
LEFT_OUT = {"text": "People landed on Mars in 1971.", "transcript_span": "landed on Mars"}


def _report_with_left_out_claim():
    skipped: list[dict] = []
    parse_claims(json.dumps({"claims": [LEFT_OUT]}), TRANSCRIPT, skipped=skipped)
    return {"input": "a.mp3", "claims": [], "skipped_claims": skipped}


def test_summary_says_how_many_and_why_but_reports_also_say_which():
    report = _report_with_left_out_claim()
    line = summary_line(report)
    assert "1 claim was left out: the quoted words are not in the transcript." in line
    assert LEFT_OUT["text"] not in line
    assert LEFT_OUT["text"] in render_markdown(report)
    assert LEFT_OUT["text"] in render_html(report)


def _rate_limit(retry_after):
    import io
    import urllib.error
    from email.message import Message

    headers = Message()
    headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(
        "https://api.example/", 429, "Too Many Requests", headers, io.BytesIO(b"{}")
    )


def test_retry_after_up_to_a_minute_is_waited_and_a_longer_one_ends_the_run():
    from vfc.errors import retry_wait

    assert retry_wait(_rate_limit("60"), 0) == 60.0
    # Not cut down to a minute: no wait at all, the error ends the run.
    assert retry_wait(_rate_limit("61"), 0) is None


def test_wav_in_a_folder_with_a_colon_is_copied_through_ffmpeg(monkeypatch, tmp_path):
    import vfc.transcribe as transcribe_mod

    copied = []
    monkeypatch.setattr(
        transcribe_mod, "extract_audio", lambda source, dest: copied.append(source)
    )
    folder = tmp_path / "talks: 2026"
    folder.mkdir()
    wav = folder / "clip.wav"
    wav.write_bytes(b"RIFF")
    plain = tmp_path / "clip.wav"
    plain.write_bytes(b"RIFF")
    work = tmp_path / "work"

    assert transcribe_mod.prepare_audio(str(wav), work) == work / "audio.wav"
    assert copied == [wav]
    assert transcribe_mod.prepare_audio(str(plain), work) == plain
    assert copied == [wav]


def test_confidence_is_a_fraction_in_markdown_and_json_and_a_percentage_in_html():
    claim = {
        "text": "The Moon is 384,400 km away.",
        "transcript_span": "384,400 km",
        "start": 1.0,
        "end": 2.0,
        "verdict": "supported",
        "confidence": 0.85,
        "evidence": [],
    }
    report = {"input": "a.mp3", "claims": [claim]}
    assert "(confidence 0.85)" in render_markdown(report)
    assert ">85%<" in render_html(report)
    assert render_json(report)["claims"][0]["confidence"] == 0.85

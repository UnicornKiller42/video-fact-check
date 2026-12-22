"""A claim time that is not a finite number, such as NaN or infinity.

Such a time may come from a cached transcript or a local Whisper word, and
report.md and report.html stopped the run at the very end with "cannot
convert float NaN to integer", after every model call was made and paid
for. report.json wrote it as a bare NaN or Infinity, which is not JSON.
The time now shows as 0:00, as a missing one does, and report.json has null.
"""

import json
import math

import pytest

from vfc.report import render_html, render_json, render_markdown


def _report(start, end):
    return {
        "input": "https://www.youtube.com/watch?v=abcdefghijk",
        "claims": [{
            "text": "Mars is red.",
            "start": start,
            "end": end,
            "transcript_span": "Mars is red",
            "verdict": "supported",
            "confidence": 0.5,
            "evidence": [{"url": "https://example.org/mars", "quote": "Mars is red."}],
        }],
    }


ODD = [math.nan, math.inf, -math.inf]


@pytest.mark.parametrize("value", ODD)
def test_markdown_shows_odd_time_as_zero(value):
    md = render_markdown(_report(value, value))
    assert "- Time: [0:00–0:00](https://www.youtube.com/watch?v=abcdefghijk&t=0s)" in md


@pytest.mark.parametrize("value", ODD)
def test_html_shows_odd_time_as_zero(value):
    page = render_html(_report(value, value))
    assert ">0:00–0:00<" in page


@pytest.mark.parametrize("value", ODD)
def test_odd_end_falls_back_to_start(value):
    md = render_markdown(_report(5.0, value))
    assert "[0:05–0:05]" in md


@pytest.mark.parametrize("value", ODD)
def test_json_has_null_for_odd_numbers(value):
    report = _report(value, value)
    report["claims"][0]["confidence"] = value
    text = json.dumps(render_json(report), indent=2, ensure_ascii=False)

    def refuse(name):
        raise ValueError(f"bare {name} in report.json")

    data = json.loads(text, parse_constant=refuse)
    claim = data["claims"][0]
    assert (claim["start"], claim["end"], claim["confidence"]) == (None, None, None)
    assert report["claims"][0]["start"] is value  # the report itself is left as it was

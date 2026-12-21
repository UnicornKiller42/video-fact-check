"""Render examples/sample/ from the synthetic fixture.

No model or search call is made: the verdicts below are written by hand to
show what a report looks like. Quotes are copied from examples/fixture/page.txt.
"""
import json
from pathlib import Path

from vfc.report import render_html, render_json, render_markdown

HERE = Path(__file__).parent
SRC = "../fixture/page.txt"
REPORT = {
    "input": "examples/fixture/transcript.json (synthetic sample, not a real video)",
    # A real run fills these in; no video, model or provider was used here.
    "video_id": None,
    "model": None,
    "provider": None,
    "claims": [
        {
            "text": "NASA landed twelve astronauts on the Moon in 1969.",
            "transcript_span": "In 1969 NASA landed twelve astronauts on the Moon",
            "start": 0.0, "end": 3.0,
            "verdict": "misleading", "confidence": 0.8,
            "reasoning": "Twelve astronauts did walk on the Moon, but across 1969 to 1972, not in 1969 alone.",
            "evidence": [{"url": SRC, "title": "Synthetic fixture page",
                          "quote": "twelve astronauts walked on the Moon between 1969 and 1972"}],
        },
        {
            "text": "The Apollo mission cost 25 billion dollars.",
            "transcript_span": "the mission cost 25 billion dollars.",
            "start": 3.4, "end": 5.4,
            "verdict": "supported", "confidence": 0.7,
            "reasoning": "The page gives about 25.4 billion dollars, so 25 billion is a fair rounding.",
            "evidence": [{"url": SRC, "title": "Synthetic fixture page",
                          "quote": "The Apollo program cost about 25.4 billion dollars"}],
        },
    ],
    # The same keys a real run writes: nothing was left out, and there was speech.
    "skipped_claims": [],
    "no_speech": False,
}

page = (HERE / "fixture" / "page.txt").read_text()
for c in REPORT["claims"]:
    for e in c["evidence"]:
        assert e["quote"] in page, e["quote"]
out = HERE / "sample"
out.mkdir(exist_ok=True)
(out / "report.html").write_text(render_html(REPORT))
(out / "report.md").write_text(render_markdown(REPORT))
(out / "report.json").write_text(json.dumps(render_json(REPORT), indent=2) + "\n")

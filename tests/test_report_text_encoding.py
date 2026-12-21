"""Reports are written as readable UTF-8, even with half an emoji in the text."""

import json

from vfc.pipeline import write_report


def _report(reasoning):
    return {
        "input": "talk.mp4",
        "video_id": None,
        "model": "m",
        "provider": "openai",
        "claims": [
            {
                "text": "Köln hat über eine Million Einwohner.",
                "transcript_span": "Köln hat über eine Million Einwohner.",
                "start": 0.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": 0.9,
                "reasoning": reasoning,
                "evidence": [],
            }
        ],
        "skipped_claims": [],
    }


def test_json_report_keeps_letters_as_written(tmp_path):
    write_report(_report("Laut Stadt Köln 😀"), tmp_path)
    raw = (tmp_path / "report.json").read_text(encoding="utf-8")
    assert "Köln hat über" in raw
    assert "😀" in raw
    assert json.loads(raw)["claims"][0]["reasoning"] == "Laut Stadt Köln 😀"


def test_lone_surrogate_from_a_model_reply_does_not_stop_the_reports(tmp_path):
    # json.loads turns the escape "\ud83d" (half an emoji) into a lone
    # surrogate, which UTF-8 cannot hold.
    reasoning = json.loads('"Cut short \\ud83d here"')
    write_report(_report(reasoning), tmp_path)
    for name in ("report.html", "report.md", "report.json"):
        text = (tmp_path / name).read_text(encoding="utf-8")
        assert "Cut short � here" in text
    data = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert data["claims"][0]["reasoning"] == "Cut short � here"

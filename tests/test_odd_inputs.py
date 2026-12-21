import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.claims import parse_claims
from vfc.report import render_html, render_markdown, summary_line

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
TRANSCRIPT = json.loads(FIXTURE.read_text())

MOON = {
    "text": "Twelve astronauts landed on the Moon.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}
MARS = {
    "text": "People landed on Mars in 1980.",
    "transcript_span": "we landed on Mars in 1980",
    "start": 5.0,
    "end": 6.0,
}


@pytest.fixture
def fakes(monkeypatch):
    sent = {}

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            sent["claims"] = user
            return json.dumps({"claims": sent.get("reply", [MOON, MARS])})
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: sent.get("transcript", TRANSCRIPT))
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    return sent


def _run(tmp_path):
    clip = tmp_path / "clip.wav"
    clip.write_text("x")
    return pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=8,
        dry_run=False,
    )


def test_parse_claims_lists_claims_not_in_transcript():
    skipped: list[dict] = []
    raw = json.dumps({"claims": [MOON, MARS, {"text": "No span."}, {"kind": "fact"}]})
    claims = parse_claims(raw, TRANSCRIPT, skipped=skipped)
    assert [claim.text for claim in claims] == [MOON["text"]]
    assert skipped == [
        {"text": MARS["text"], "reason": "quote_not_found"},
        {"text": "No span.", "reason": "no_quote"},
    ]


def test_claim_not_in_transcript_is_named_in_the_report(fakes, tmp_path):
    report = _run(tmp_path)
    assert [claim["text"] for claim in report["claims"]] == [MOON["text"]]
    assert report["skipped_claims"] == [{"text": MARS["text"], "reason": "quote_not_found"}]
    assert "1 claim was left out" in summary_line(report)
    assert "Mars" in render_markdown(report)
    assert "Mars" in render_html(report)
    saved = json.loads((tmp_path / "out" / "report.json").read_text())
    assert saved["skipped_claims"] == [{"text": MARS["text"], "reason": "quote_not_found"}]


def test_only_claims_not_in_transcript_is_not_silent(fakes, tmp_path):
    fakes["reply"] = [MARS]
    report = _run(tmp_path)
    assert report["claims"] == []
    line = summary_line(report)
    assert line.startswith("No checkable claims found.")
    assert "1 claim was left out" in line
    assert "Mars" in render_markdown(report)


def test_three_hour_transcript_prompt_stays_small(fakes, tmp_path):
    words = [
        {"word": f"w{i % 50}", "start": i * 0.4, "end": i * 0.4 + 0.3}
        for i in range(27_000)  # three hours at 150 words a minute
    ]
    fakes["transcript"] = {"text": " ".join(w["word"] for w in words), "words": words}
    fakes["reply"] = []
    _run(tmp_path)
    payload = json.loads(fakes["claims"])
    assert "words" not in payload
    # Every word with its times was about 1.5 MB; a rough position is enough.
    assert len(fakes["claims"]) < 300_000
    marks = payload["time_marks"]
    assert marks[0] == [0.0, "w0 w1 w2 w3 w4 w5"]
    assert len(marks) == 360
    assert all(later[0] - earlier[0] >= 30 for earlier, later in zip(marks, marks[1:]))


def test_short_transcript_keeps_word_level_payload(fakes, tmp_path):
    fakes["reply"] = []
    _run(tmp_path)
    assert "time_marks" not in pipeline.CLAIM_SYSTEM
    payload = json.loads(fakes["claims"])
    assert payload == {
        "transcript": TRANSCRIPT["text"],
        "words": TRANSCRIPT["words"],
        "max_claims": 8,
    }


def test_switch_to_time_marks_only_over_the_limit(monkeypatch):
    transcript = {"text": "a b", "words": [{"word": "a", "start": 0.0, "end": 0.5}]}
    small = pipeline.claim_request(transcript, 3)
    assert "words" in json.loads(small)
    monkeypatch.setattr(pipeline, "WORDS_PAYLOAD_LIMIT", len(small) - 1)
    payload = json.loads(pipeline.claim_request(transcript, 3))
    assert payload == {
        "transcript": "a b",
        "time_marks": [[0.0, "a"]],
        "time_marks_note": pipeline.TIME_MARKS_NOTE,
        "max_claims": 3,
    }


def test_time_marks_skip_unreadable_words():
    words = [None, {"word": "a", "start": "x"}, {"word": "b", "start": 2.0}]
    assert pipeline.time_marks(words) == [[2.0, "b"]]
    assert pipeline.time_marks(None) == []


def test_payload_exactly_at_the_limit_keeps_every_word(monkeypatch):
    transcript = {"text": "a b", "words": [{"word": "a", "start": 0.0, "end": 0.5}]}
    small = pipeline.claim_request(transcript, 3)
    monkeypatch.setattr(pipeline, "WORDS_PAYLOAD_LIMIT", len(small))
    payload = json.loads(pipeline.claim_request(transcript, 3))
    assert payload == {"transcript": "a b", "words": transcript["words"], "max_claims": 3}

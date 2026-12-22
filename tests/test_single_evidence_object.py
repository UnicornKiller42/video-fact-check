"""One source given as an object, not a list of one, still counts.

With a single source the model often writes "evidence": {"url": ..., "quote":
...}. That was thrown away as not a list, so the verified quote was lost and
a supported or contradicted verdict was downgraded to unverifiable with
"no quote survived verbatim checks". The quote is still checked against
the page like any other.
"""

import json
from pathlib import Path

import vfc.pipeline as pipeline

URL = "https://a.example.test/moon"
PAGE = "In 1969 the crew of Apollo 11 landed on the Moon after a four day trip."
QUOTE = "the crew of Apollo 11 landed on the Moon"


def test_single_evidence_object_is_read_as_one_source(monkeypatch):
    raw = json.dumps({"verdict": "supported", "confidence": 0.9, "evidence": {"url": URL, "quote": QUOTE}})
    monkeypatch.setattr(pipeline, "complete", lambda *args: raw)
    result = pipeline.judge_claim("fake", "fake-model", "claim", [])
    assert result["evidence"] == [{"url": URL, "quote": QUOTE}]


def _run(monkeypatch, tmp_path, quote):
    transcript = json.loads((Path(__file__).parent / "fixtures" / "transcript.json").read_text())

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            claim = {
                "text": "Twelve astronauts landed on the Moon.",
                "transcript_span": "landed twelve astronauts on the Moon",
                "start": 1.0,
                "end": 3.0,
            }
            return json.dumps({"claims": [claim]})
        return json.dumps(
            {"verdict": "supported", "confidence": 0.9, "reasoning": "x", "evidence": {"url": URL, "quote": quote}}
        )

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [{"url": URL, "title": "Moon"}])
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: PAGE)
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    report = pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )
    return report["claims"][0]


def test_verdict_with_one_source_object_keeps_its_label(monkeypatch, tmp_path):
    claim = _run(monkeypatch, tmp_path, QUOTE)
    assert claim["verdict"] == "supported"
    assert claim["evidence"] == [{"url": URL, "title": "Moon", "quote": QUOTE}]


def test_made_up_quote_in_one_source_object_is_still_dropped(monkeypatch, tmp_path):
    claim = _run(monkeypatch, tmp_path, "the crew never left Earth")
    assert claim["verdict"] == "unverifiable"
    assert claim["evidence"] == []

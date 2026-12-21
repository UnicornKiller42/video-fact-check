import json
from pathlib import Path

import vfc.pipeline as pipeline
from vfc.claims import parse_claims
from vfc.quotes import filter_quotes

TRANSCRIPT = {"text": "In 1969 NASA landed twelve astronauts on the Moon.", "words": []}
PAGE = "In 1969 the crew of Apollo 11 landed on the Moon after a four day trip."
QUOTE = "the crew of Apollo 11 landed on the Moon"
URL = "https://a.example.test/moon"


def _parse(**item):
    skipped: list[dict] = []
    claims = parse_claims(
        json.dumps({"claims": [{"start": 1, "end": 2, **item}]}), TRANSCRIPT, skipped=skipped
    )
    return claims, skipped


def test_list_as_claim_text_is_skipped_not_printed():
    claims, skipped = _parse(text=["a", "b"], transcript_span="landed twelve astronauts")
    assert claims == []
    assert skipped == [{"text": "landed twelve astronauts", "reason": "no_text"}]


def test_list_as_quote_is_skipped_not_printed():
    claims, skipped = _parse(text="NASA landed twelve.", transcript_span=["landed twelve astronauts"])
    assert claims == []
    assert skipped == [{"text": "NASA landed twelve.", "reason": "no_quote"}]


def test_non_text_evidence_quote_is_dropped():
    evidence = [{"url": URL, "quote": [QUOTE]}, {"url": URL, "quote": 1969}, {"url": URL, "quote": QUOTE}]
    assert filter_quotes(evidence, {URL: PAGE}) == [{"url": URL, "quote": QUOTE}]


def test_run_survives_list_quote_from_verdict_model(monkeypatch, tmp_path):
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
        evidence = [{"url": URL, "quote": [QUOTE]}]
        return json.dumps({"verdict": "supported", "confidence": 0.9, "evidence": evidence})

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [{"url": URL, "title": "T"}])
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
    claim = report["claims"][0]
    assert claim["verdict"] == "unverifiable"
    assert claim["evidence"] == []

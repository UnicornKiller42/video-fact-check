"""Claims are listed in the reports in the order they are said in the video."""

import json
from pathlib import Path

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


def test_claims_are_reported_in_video_order(monkeypatch, tmp_path):
    transcript = json.loads(FIXTURE.read_text())
    # The model lists the later claim first; the quotes fix the times.
    reply = {"claims": [
        {"text": "The mission cost 25 billion dollars.",
         "transcript_span": "the mission cost 25 billion dollars", "start": 3.4, "end": 5.4},
        {"text": "NASA landed twelve astronauts on the Moon.",
         "transcript_span": "NASA landed twelve astronauts on the Moon", "start": 0.6, "end": 3.0},
    ]}

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps(reply)
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    out = tmp_path / "out"
    report = pipeline.run(
        str(clip), out_dir=out, cache_dir=tmp_path / "cache", model=None,
        provider=None, max_claims=5, dry_run=False,
    )
    assert [c["start"] for c in report["claims"]] == [0.6, 3.4]
    md = (out / "report.md").read_text()
    assert md.index("## 1. NASA landed") < md.index("## 2. The mission cost")
    saved = json.loads((out / "report.json").read_text())
    assert [c["start"] for c in saved["claims"]] == [0.6, 3.4]

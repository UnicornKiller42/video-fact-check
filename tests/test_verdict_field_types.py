import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline

URL = "https://a.example.test/moon"
PAGE = "In 1969 the crew of Apollo 11 landed on the Moon after a four day trip."
QUOTE = "the crew of Apollo 11 landed on the Moon"


def _judge(monkeypatch, **fields):
    monkeypatch.setattr(pipeline, "complete", lambda *args: json.dumps(fields))
    return pipeline.judge_claim("fake", "fake-model", "claim", [])


def test_list_reasoning_is_joined_not_printed_as_a_list(monkeypatch):
    result = _judge(monkeypatch, verdict="supported", reasoning=["First point.", " Second point. "])
    assert result["reasoning"] == "First point. Second point."


@pytest.mark.parametrize("value", [{"why": "x"}, 42, None, ["a", 1], []])
def test_other_reasoning_types_are_dropped(monkeypatch, value):
    result = _judge(monkeypatch, verdict="supported", reasoning=value)
    assert result["reasoning"] == ""


def test_list_verdict_label_is_read_as_text(monkeypatch):
    assert _judge(monkeypatch, verdict=[" Supported "])["verdict"] == "supported"


@pytest.mark.parametrize("value", [["supported", "contradicted"], {"v": "supported"}, 1, None])
def test_other_verdict_types_fall_back_to_unverifiable(monkeypatch, value):
    assert _judge(monkeypatch, verdict=value)["verdict"] == "unverifiable"


@pytest.mark.parametrize("value", [[0.9], {"value": 0.9}, None, "very"])
def test_non_number_confidence_falls_back_to_zero(monkeypatch, value):
    assert _judge(monkeypatch, verdict="supported", confidence=value)["confidence"] == 0.0


def test_list_title_and_reasoning_reach_the_report_as_text(monkeypatch, tmp_path):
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
            {
                "verdict": ["supported"],
                "confidence": 0.9,
                "reasoning": ["Apollo 11 landed.", "Twelve walked in total."],
                "evidence": [{"url": URL, "quote": QUOTE}],
            }
        )

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: [{"url": URL, "title": ["Moon", "landing"]}]
    )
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
    assert claim["verdict"] == "supported"
    assert claim["reasoning"] == "Apollo 11 landed. Twelve walked in total."
    assert claim["evidence"] == [{"url": URL, "title": "Moon landing", "quote": QUOTE}]
    markdown = next((tmp_path / "out").rglob("*.md")).read_text()
    assert "['" not in markdown

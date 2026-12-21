import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


def _judge(monkeypatch, raw):
    monkeypatch.setattr(pipeline, "complete", lambda *args: raw)
    return pipeline.judge_claim("fake", "fake-model", "claim", [])


@pytest.mark.parametrize(
    "raw",
    [
        "I cannot determine this from the passages.",
        '```json\n{"verdict": "supported"}\n```\nNote: see {source}.',
        "",
    ],
)
def test_unparseable_verdict_is_unverifiable_not_a_crash(monkeypatch, raw):
    result = _judge(monkeypatch, raw)
    assert result["verdict"] in pipeline.VERDICTS
    assert 0.0 <= result["confidence"] <= 1.0


def test_fenced_verdict_with_trailing_braces_is_parsed(monkeypatch):
    raw = '```json\n{"verdict": "contradicted", "confidence": 0.7}\n```\nSee {x}.'
    result = _judge(monkeypatch, raw)
    assert result["verdict"] == "contradicted"
    assert result["confidence"] == 0.7


def test_non_dict_evidence_and_nan_confidence_are_dropped(monkeypatch):
    raw = json.dumps(
        {"verdict": " Supported ", "confidence": "nan", "evidence": ["a quote", None]}
    )
    result = _judge(monkeypatch, raw)
    assert result["verdict"] == "supported"
    assert result["confidence"] == 0.0
    assert result["evidence"] == []
    assert pipeline.filter_quotes(result["evidence"], {}) == []


def test_run_survives_garbage_verdict_response(monkeypatch, tmp_path):
    transcript = json.loads(FIXTURE.read_text())

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps(
                {
                    "claims": [
                        {
                            "text": "Twelve astronauts landed on the Moon.",
                            "transcript_span": "landed twelve astronauts on the Moon",
                            "start": 1.0,
                            "end": 3.0,
                        }
                    ]
                }
            )
        return json.dumps({"verdict": "supported", "confidence": 0.9, "evidence": ["x"]})

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    report = pipeline.run(
        str(source),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )
    assert report["claims"][0]["verdict"] == "unverifiable"
    assert (tmp_path / "out" / "report.json").exists()


@pytest.mark.parametrize(
    "value, expected",
    [
        (85, 0.85),
        ("85%", 0.85),
        (" 85 % ", 0.85),
        ("85", 0.85),
        (0.85, 0.85),
        ("0.85", 0.85),
        (1, 1.0),
        ("100%", 1.0),
        ("0.5%", 0.005),
        (250, 1.0),
        (-3, 0.0),
        ("high", 0.0),
        (None, 0.0),
        (True, 0.0),
    ],
)
def test_percentage_confidence_is_scaled(monkeypatch, value, expected):
    raw = json.dumps({"verdict": "supported", "confidence": value})
    result = _judge(monkeypatch, raw)
    assert result["confidence"] == pytest.approx(expected)


def test_downgraded_verdict_has_zero_confidence(monkeypatch, tmp_path):
    transcript = json.loads(FIXTURE.read_text())

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps(
                {
                    "claims": [
                        {
                            "text": "Twelve astronauts landed on the Moon.",
                            "transcript_span": "landed twelve astronauts on the Moon",
                            "start": 1.0,
                            "end": 3.0,
                        }
                    ]
                }
            )
        return json.dumps(
            {
                "verdict": "supported",
                "confidence": 0.95,
                "reasoning": "The source says so.",
                "evidence": [{"url": "https://example.org/a", "quote": "not on the page"}],
            }
        )

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(
        pipeline,
        "search",
        lambda q, limit, backend: [{"url": "https://example.org/a", "title": "A"}],
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "Twelve people walked on the Moon.")
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    report = pipeline.run(
        str(source),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )
    claim = report["claims"][0]
    assert claim["verdict"] == "unverifiable"
    assert claim["confidence"] == 0.0
    assert "downgraded" in claim["reasoning"]

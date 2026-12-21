import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
PAGE = "In 1969 the crew of Apollo 11 landed on the Moon after a four day trip."
QUOTE = "the crew of Apollo 11 landed on the Moon"


@pytest.fixture
def run_with(monkeypatch, tmp_path):
    transcript = json.loads(FIXTURE.read_text())

    def go(hits, evidence):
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
                {"verdict": "supported", "confidence": 0.9, "reasoning": "r", "evidence": evidence}
            )

        monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
        monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
        monkeypatch.setattr(pipeline, "complete", fake_complete)
        monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
        monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
        monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: hits)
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
        return report["claims"][0]["evidence"], tmp_path / "out"

    return go


def test_title_comes_from_search_result_not_model(run_with):
    evidence, out = run_with(
        [{"url": "https://blog.example.test/moon", "title": "My moon blog"}],
        [
            {
                "url": "https://blog.example.test/moon",
                "title": "NASA official Apollo record",
                "quote": QUOTE,
            }
        ],
    )
    assert evidence == [
        {"url": "https://blog.example.test/moon", "title": "My moon blog", "quote": QUOTE}
    ]
    html = (out / "report.html").read_text()
    md = (out / "report.md").read_text()
    assert "NASA official" not in html and "NASA official" not in md
    assert "My moon blog" in html


def test_model_title_dropped_when_result_has_none(run_with):
    evidence, out = run_with(
        [{"url": "https://blog.example.test/moon"}],
        [{"url": "https://blog.example.test/moon", "title": "NASA", "quote": QUOTE}],
    )
    assert evidence[0]["title"] == ""
    assert "- <https://blog.example.test/moon>" in (out / "report.md").read_text()


def test_evidence_in_json_has_only_string_fields(run_with):
    evidence, out = run_with(
        [{"url": "https://blog.example.test/moon", "title": "My moon blog"}],
        [
            {
                "url": "https://blog.example.test/moon",
                "title": {"text": "x"},
                "quote": QUOTE,
                "note": ["model", "extras"],
                "confidence": 2,
            }
        ],
    )
    data = json.loads((out / "report.json").read_text())
    item = data["claims"][0]["evidence"][0]
    assert sorted(item) == ["quote", "title", "url"]
    assert all(isinstance(value, str) for value in item.values())

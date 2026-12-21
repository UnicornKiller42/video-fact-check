import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
PAGE = "In 1969 the crew of Apollo 11 landed on the Moon after a four day trip."
QUOTE = "the crew of Apollo 11 landed on the Moon"
FETCHED = "https://www.example.test/apollo/11"


@pytest.fixture
def judge(monkeypatch, tmp_path):
    transcript = json.loads(FIXTURE.read_text())

    def go(model_url):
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
            evidence = [{"url": model_url, "quote": QUOTE}]
            return json.dumps(
                {"verdict": "supported", "confidence": 0.9, "reasoning": "r", "evidence": evidence}
            )

        monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
        monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
        monkeypatch.setattr(pipeline, "complete", fake_complete)
        monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
        monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
        monkeypatch.setattr(
            pipeline, "search", lambda q, limit, backend: [{"url": FETCHED, "title": "Apollo 11"}]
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
        return report["claims"][0]

    return go


@pytest.mark.parametrize(
    "model_url",
    [
        FETCHED + "/",
        FETCHED + "#landing",
        "HTTPS://WWW.Example.test/apollo/11",
        " " + FETCHED + " ",
        "http://www.example.test/apollo/11",
        FETCHED + "?utm_source=feed",
    ],
)
def test_quote_kept_when_model_copies_the_url_slightly_differently(judge, model_url):
    claim = judge(model_url)
    assert claim["verdict"] == "supported"
    assert claim["confidence"] == 0.9
    # The report links the page that was fetched, not the model's spelling.
    assert claim["evidence"] == [{"url": FETCHED, "title": "Apollo 11", "quote": QUOTE}]


@pytest.mark.parametrize(
    "model_url",
    [
        "https://www.example.test/apollo/12",  # another path is another page
        "https://www.example.test/apollo/11?page=2",  # so is another query
        "http://evil.example.test/apollo/11",
        "not a url",
        "http://[::1",  # unparseable
    ],
)
def test_quote_from_another_page_is_still_dropped(judge, model_url):
    claim = judge(model_url)
    assert claim["verdict"] == "unverifiable"
    assert claim["evidence"] == []


def test_exact_url_is_left_as_it_is():
    pages = {FETCHED: PAGE}
    evidence = [{"url": FETCHED, "quote": QUOTE}, {"url": 5, "quote": QUOTE}]
    assert pipeline.match_evidence_urls(evidence, pages) == evidence

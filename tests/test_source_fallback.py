"""A search result that cannot be read does not use up one of the three sources."""

import json
from pathlib import Path

import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
PAGE = "Twelve astronauts walked on the Moon between 1969 and 1972."


def _run(monkeypatch, tmp_path, hits, fetch):
    transcript = json.loads(FIXTURE.read_text())
    sent = []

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
        sent.append([passage["url"] for passage in json.loads(user)["passages"]])
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: hits)
    monkeypatch.setattr(pipeline, "fetch_page", fetch)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
        search_choice="tavily",
    )
    return sent


HITS = [{"url": f"https://{name}.example.test/", "title": name} for name in "abcde"]


def test_failed_fetch_is_replaced_by_the_next_result(monkeypatch, tmp_path):
    fetched = []

    def fetch(url):
        fetched.append(url)
        if url.startswith("https://a."):
            raise OSError("403 Forbidden")
        return PAGE

    sent = _run(monkeypatch, tmp_path, HITS, fetch)
    urls = [hit["url"] for hit in HITS]
    assert sent == [urls[1:4]]
    assert fetched == urls[:4]


def test_page_without_text_is_replaced(monkeypatch, tmp_path):
    sent = _run(
        monkeypatch, tmp_path, HITS, lambda url: "" if url.startswith("https://b.") else PAGE
    )
    urls = [hit["url"] for hit in HITS]
    assert sent == [[urls[0], urls[2], urls[3]]]


def test_unfetchable_result_does_not_take_a_slot(monkeypatch, tmp_path):
    hits = [{"url": "http://127.0.0.1/", "title": "local"}] + HITS
    sent = _run(monkeypatch, tmp_path, hits, lambda url: PAGE)
    assert sent == [[hit["url"] for hit in HITS[:3]]]


def test_no_more_than_three_pages_are_fetched(monkeypatch, tmp_path):
    fetched = []

    def fetch(url):
        fetched.append(url)
        return PAGE

    sent = _run(monkeypatch, tmp_path, HITS, fetch)
    assert fetched == [hit["url"] for hit in HITS[:3]]
    assert sent == [fetched]

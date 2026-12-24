import json
import os
from pathlib import Path

import vfc.pipeline as pipeline
import vfc.search as search
from vfc.cache import DiskCache

# json.loads turns the escape "\ud83d" (half an emoji) into a lone
# surrogate, which UTF-8 cannot hold.
SPLIT_EMOJI = json.loads('"Apollo 11 landed in 1969 \\ud83d"')


def test_cache_takes_a_key_with_a_lone_surrogate(tmp_path):
    cache = DiskCache(tmp_path)
    cache.set("search", f"tavily\n{SPLIT_EMOJI}", [{"url": "https://example.org/a"}])
    assert cache.get("search", f"tavily\n{SPLIT_EMOJI}") == [{"url": "https://example.org/a"}]
    # A file path with a byte that is not UTF-8, as Linux reads it.
    path_key = "file:" + os.fsdecode(b"/videos/caf\xe9.wav") + ":9:1"
    cache.set("transcript", path_key, {"text": "x"})
    assert cache.get("transcript", path_key) == {"text": "x"}
    assert cache.get("transcript", "file:/videos/caf�.wav:9:1") is None


def test_cache_names_of_other_keys_are_unchanged(tmp_path):
    cache = DiskCache(tmp_path)
    cache.set("search", "tavily\nKöln 😀", [{"url": "https://example.org/a"}])
    # The name the cache gave such a key before lone surrogates were taken.
    import hashlib

    digest = hashlib.sha256("search\ntavily\nKöln 😀".encode()).hexdigest()
    assert (tmp_path / "search" / f"{digest}.json").is_file()


def test_search_query_drops_a_lone_surrogate():
    assert search.search_query(SPLIT_EMOJI) == "Apollo 11 landed in 1969"
    assert search.search_query(json.loads('"Apollo\\ud83dlanded"')) == "Apollo landed"
    # Brave and DuckDuckGo put the query in the URL, where it must encode.
    assert "q=Apollo+11" in search.urllib.parse.urlencode({"q": search.search_query(SPLIT_EMOJI)})


def test_claim_with_a_split_emoji_finishes_the_run(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("TAVILY_API_KEY", "k")
    words = [
        {"word": word, "start": float(i), "end": i + 0.5}
        for i, word in enumerate("Apollo 11 landed in 1969".split())
    ]
    transcript = {"text": "Apollo 11 landed in 1969", "words": words}
    source = tmp_path / "clip.wav"
    source.write_bytes(b"RIFF")
    monkeypatch.setattr(pipeline, "prepare_audio", lambda s, w: Path(s))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return (
                '{"claims": [{"text": "Apollo 11 landed in 1969 \\ud83d", '
                '"transcript_span": "Apollo 11 landed in 1969", "start": 0, "end": 4, '
                '"kind": "fact"}]}'
            )
        return json.dumps(
            {
                "verdict": "supported",
                "confidence": 0.9,
                "reasoning": "The page says so.",
                "evidence": [{"url": "https://example.org/a", "quote": "Apollo 11 landed in 1969"}],
            }
        )

    searches = []

    def fake_search(query, limit=5, backend=None):
        searches.append(query)
        return [{"url": "https://example.org/a", "title": "A"}]

    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "search", fake_search)
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "Apollo 11 landed in 1969.")

    def run():
        return pipeline.run(
            str(source),
            out_dir=tmp_path / "out",
            cache_dir=tmp_path / "cache",
            model=None,
            provider=None,
            max_claims=3,
            dry_run=False,
        )

    report = run()
    assert [claim["verdict"] for claim in report["claims"]] == ["supported"]
    assert (tmp_path / "out" / "report.html").is_file()
    # The search results were cached, so a rerun does not search again.
    run()
    assert len(searches) == 1

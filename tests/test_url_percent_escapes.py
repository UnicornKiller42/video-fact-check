"""A URL written with or without percent escapes names the same page."""

import pytest

import vfc.pipeline as pipeline
from vfc.search import dedupe_results, normalize_url

PAGE = "The film was shot in a small cafe in Lyon over six weeks."
QUOTE = "shot in a small cafe in Lyon"
FETCHED = "https://en.wikipedia.test/wiki/Caf%C3%A9_%28film%29"


@pytest.mark.parametrize(
    "model_url",
    [
        "https://en.wikipedia.test/wiki/Café_(film)",
        "https://en.wikipedia.test/wiki/Caf%c3%a9_(film)",
        "https://en.wikipedia.test/wiki/Caf%C3%A9_%28film%29/",
    ],
)
def test_quote_kept_when_model_writes_the_path_escaped_differently(model_url):
    pages = {FETCHED: PAGE}
    evidence = [{"url": model_url, "quote": QUOTE}]
    assert pipeline.match_evidence_urls(evidence, pages) == [{"url": FETCHED, "quote": QUOTE}]


def test_escaped_and_plain_results_are_one_page():
    results = [
        {"url": "https://example.test/wiki/Caf%C3%A9", "title": "escaped"},
        {"url": "https://example.test/wiki/Café", "title": "plain"},
        {"url": "https://example.test/wiki/%7Euser", "title": "tilde"},
        {"url": "https://example.test/wiki/~user", "title": "tilde again"},
    ]
    assert [item["title"] for item in dedupe_results(results, limit=5)] == ["escaped", "tilde"]


def test_an_escaped_slash_is_still_another_path():
    assert normalize_url("https://example.test/a%2Fb") != normalize_url("https://example.test/a/b")
    # Bytes that are not UTF-8 are kept apart, not folded into one mark.
    assert normalize_url("https://example.test/%FF") != normalize_url("https://example.test/%FE")
    assert normalize_url("https://example.test/%FF") == normalize_url("https://example.test/%ff")

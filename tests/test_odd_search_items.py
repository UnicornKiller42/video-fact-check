"""A search reply with a null or malformed result keeps the other results.

A null in Tavily's or Brave's result list, or a URL that is not text, ended
the whole run with a Python traceback, after the transcription and claim
calls were paid for.
"""

import json

import pytest

import vfc.search as search_mod


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")


ODD_ITEMS = [None, "https://a.example/", 5, {"url": ["https://c.example/"]}, {"url": 7}]
GOOD = {"url": "https://b.example/x", "title": "B", "content": "b", "description": "b"}


def test_tavily_skips_null_and_malformed_results(monkeypatch):
    monkeypatch.setattr(
        search_mod, "_post_json", lambda *a: {"results": [*ODD_ITEMS, GOOD]}
    )
    results = search_mod.search("q", limit=5, backend="tavily")
    assert [r["url"] for r in results] == ["https://b.example/x"]


def test_brave_skips_null_and_malformed_results(monkeypatch):
    body = {"web": {"results": [*ODD_ITEMS, GOOD]}}
    monkeypatch.setattr(search_mod, "_get", lambda url, headers=None: json.dumps(body))
    results = search_mod.search("q", limit=5, backend="brave")
    assert [r["url"] for r in results] == ["https://b.example/x"]


def test_tavily_title_that_is_not_text_is_left_empty(monkeypatch):
    item = {"url": "https://b.example/x", "title": {"x": 1}, "content": ["y"]}
    monkeypatch.setattr(search_mod, "_post_json", lambda *a: {"results": [item]})
    (result,) = search_mod.search("q", limit=5, backend="tavily")
    assert result["title"] == ""
    assert result["snippet"] == ""

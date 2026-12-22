"""A claim with nothing left to search for is not sent to the search service.

A claim of only quote marks and dashes became an empty query once those were
stripped, and Brave and Tavily refuse an empty query with an HTTP error.
"""

import pytest

import vfc.search as search_mod


@pytest.mark.parametrize("backend", ["tavily", "brave", "duckduckgo"])
@pytest.mark.parametrize("claim", ['"', "-", '" - "'])
def test_empty_query_is_not_sent(monkeypatch, backend, claim):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    monkeypatch.setattr(search_mod, "_pause_between_ddg", lambda: None)

    def refuse(*args, **kwargs):
        raise AssertionError("an empty query was sent")

    monkeypatch.setattr(search_mod, "_post_json", refuse)
    monkeypatch.setattr(search_mod, "_get", refuse)
    assert search_mod.search(claim, limit=5, backend=backend) == []

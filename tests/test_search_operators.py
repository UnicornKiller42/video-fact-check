"""Claim text is not read as search operators.

Brave and DuckDuckGo read "-word" as "leave out pages with word" and text in
double quotes as an exact phrase, so "-40 degrees" dropped every page that
says 40, and a quote cut open at the length limit made the rest one phrase.
"""

import urllib.parse

import pytest

import vfc.search as search_mod
from vfc.search import search_query


@pytest.fixture
def sent(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    monkeypatch.setattr(search_mod, "_pause_between_ddg", lambda: None)
    queries = []

    def fake_post(url, payload, headers):
        queries.append(payload["query"])
        return {"results": []}

    def fake_get(url, headers=None, **kwargs):
        queries.append(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0])
        return '{"web": {"results": []}}'

    monkeypatch.setattr(search_mod, "_post_json", fake_post)
    monkeypatch.setattr(search_mod, "_get", fake_get)
    return queries


def test_minus_before_a_number_does_not_exclude_it():
    assert search_query("Yakutsk reaches -40 degrees in winter") == (
        "Yakutsk reaches 40 degrees in winter"
    )


def test_double_quotes_do_not_make_a_phrase():
    assert search_query('NASA called Apollo 11 "a total success') == (
        "NASA called Apollo 11 a total success"
    )
    assert search_query('He said " it " twice') == "He said it twice"


def test_hyphens_inside_words_are_kept():
    assert search_query("A well-known 3-2 win") == "A well-known 3-2 win"


@pytest.mark.parametrize("backend", ["tavily", "brave", "duckduckgo"])
def test_every_backend_gets_the_plain_query(sent, backend):
    search_mod.search('GDP fell by -3% in "2020', limit=5, backend=backend)
    assert sent == ["GDP fell by 3% in 2020"]

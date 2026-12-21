import urllib.parse

import pytest

import vfc.search as search_mod
from vfc.search import MAX_QUERY_CHARS, MAX_QUERY_WORDS, search_query


@pytest.fixture
def sent(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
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


@pytest.mark.parametrize("backend", ["tavily", "brave"])
def test_long_claim_is_cut_to_what_the_service_takes(sent, backend):
    claim = "The report said " + " ".join(f"item{i}" for i in range(90)) + "."
    search_mod.search(claim, backend=backend)
    (query,) = sent
    assert len(query) <= MAX_QUERY_CHARS
    assert len(query.split()) == MAX_QUERY_WORDS
    assert claim.startswith(query)


def test_long_words_are_cut_by_characters_between_words():
    claim = " ".join(["supercalifragilistic" * 2] * 20)
    query = search_query(claim)
    assert len(query) <= MAX_QUERY_CHARS
    assert claim.startswith(query + " ")


def test_one_huge_word_is_cut_inside_it():
    assert search_query("x" * 1000) == "x" * MAX_QUERY_CHARS


def test_short_claim_is_sent_as_one_line():
    assert search_query("The Moon\nlanding  was in 1969.") == "The Moon landing was in 1969."


def test_query_of_exactly_the_character_limit_is_kept_whole():
    words = ["a" * 40] + ["b" * 39] * 9  # 40 + 9 * 39 + 9 spaces = 400
    query = " ".join(words)
    assert len(query) == MAX_QUERY_CHARS
    assert search_query(query) == query
    assert search_query(query + " extra") == query

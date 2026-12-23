"""A Tavily or Brave reply that is not a JSON object ends the run with one line.

A list, string, number or null reply, or a Brave "web" part that is a
string or number, ended the run with an AttributeError traceback instead
of the one-line error a reply that is not JSON gives.
"""

import json

import pytest

import vfc.search as search_mod
from vfc.errors import ServiceError


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")


ODD_REPLIES = [[{"url": "https://a.example/"}], "results", 5, None]
GOOD = {"url": "https://b.example/x", "title": "B", "content": "b", "description": "b"}


@pytest.mark.parametrize("reply", ODD_REPLIES)
def test_tavily_reply_that_is_not_an_object_is_one_line(monkeypatch, reply):
    monkeypatch.setattr(search_mod, "_post_json", lambda *a: reply)
    with pytest.raises(ServiceError) as caught:
        search_mod.search("q", limit=5, backend="tavily")
    assert str(caught.value) == (
        "The Tavily search request failed: the reply was not a JSON object"
    )


@pytest.mark.parametrize("reply", ODD_REPLIES)
def test_brave_reply_that_is_not_an_object_is_one_line(monkeypatch, reply):
    monkeypatch.setattr(
        search_mod, "_get", lambda url, headers=None: json.dumps(reply)
    )
    with pytest.raises(ServiceError) as caught:
        search_mod.search("q", limit=5, backend="brave")
    assert str(caught.value) == (
        "The Brave search request failed: the reply was not a JSON object"
    )


@pytest.mark.parametrize("web", ["results", 5, [GOOD], None])
def test_brave_web_part_that_is_not_an_object_gives_no_results(monkeypatch, web):
    body = {"web": web}
    monkeypatch.setattr(search_mod, "_get", lambda url, headers=None: json.dumps(body))
    assert search_mod.search("q", limit=5, backend="brave") == []


def test_good_replies_are_read_as_before(monkeypatch):
    monkeypatch.setattr(search_mod, "_post_json", lambda *a: {"results": [GOOD]})
    tavily = search_mod.search("q", limit=5, backend="tavily")
    body = {"web": {"results": [GOOD]}}
    monkeypatch.setattr(search_mod, "_get", lambda url, headers=None: json.dumps(body))
    brave = search_mod.search("q", limit=5, backend="brave")
    assert tavily == brave == [{"url": "https://b.example/x", "title": "B", "snippet": "b"}]

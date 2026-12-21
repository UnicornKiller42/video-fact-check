import json

from vfc import search as search_mod
from vfc.search import parse_duckduckgo_html


def test_duckduckgo_title_and_snippet_entities_are_read_as_text():
    html = (
        '<div class="result"><a rel="nofollow" class="result__a" href="https://a.example/x">'
        "AT&amp;T&#x27;s <b>Apollo</b>&#x27;s &quot;deal&quot;</a>"
        '<a class="result__snippet" href="https://a.example/x">Tom &amp; <b>Jerry</b>&#x27;s</a></div>'
    )
    (result,) = parse_duckduckgo_html(html, limit=5)
    assert result["title"] == "AT&T's Apollo's \"deal\""
    assert result["snippet"] == "Tom & Jerry's"


def test_brave_title_and_description_markup_is_dropped(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    body = {
        "web": {
            "results": [
                {
                    "url": "https://a.example/x",
                    "title": "What&#x27;s the <strong>Apollo</strong> program? | NASA &amp; ESA",
                    "description": "The <strong>Apollo</strong> program&#x27;s crew",
                },
                {"url": "https://b.example/y", "title": None},
            ]
        }
    }
    monkeypatch.setattr(search_mod, "_get", lambda url, headers=None: json.dumps(body))
    results = search_mod.search("q", limit=5, backend="brave")
    assert results[0]["title"] == "What's the Apollo program? | NASA & ESA"
    assert results[0]["snippet"] == "The Apollo program's crew"
    assert results[1]["title"] == ""
    assert results[1]["snippet"] == ""


def test_tavily_title_keeps_plain_text(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    body = {"results": [{"url": "https://a.example/x", "title": "Rock & roll < 1960", "content": "x"}]}
    monkeypatch.setattr(search_mod, "_post_json", lambda url, payload, headers: body)
    (result,) = search_mod.search("q", limit=5, backend="tavily")
    assert result["title"] == "Rock & roll < 1960"

import json
import urllib.parse

from vfc import search as search_mod
from vfc.search import parse_duckduckgo_html


def _ddg_result(href, title="Title", snippet="Snippet"):
    return (
        f'<div class="result"><a rel="nofollow" class="result__a" href="{href}">{title}</a>'
        f'<a class="result__snippet" href="{href}">{snippet}</a></div>'
    )


def _redirect(url):
    return "//duckduckgo.com/l/?uddg=" + urllib.parse.quote(url, safe="") + "&amp;rut=abc"


def test_normalize_url_ignores_case_fragment_and_trailing_slash():
    from vfc.search import normalize_url

    assert normalize_url("HTTPS://Example.COM/Page/#top") == "https://example.com/Page"
    assert normalize_url("https://example.com/") == normalize_url("https://example.com")
    assert normalize_url("https://example.com/a?x=1") != normalize_url("https://example.com/a?x=2")
    assert normalize_url("https://example.com/Page") != normalize_url("https://example.com/page")


def test_duckduckgo_drops_ads_and_duplicate_urls():
    html = "".join(
        [
            _ddg_result(
                "https://duckduckgo.com/y.js?ad_domain=shop.example&amp;ad_provider=bing&amp;u3=x",
                "Ad",
            ),
            _ddg_result(_redirect("https://nasa.gov/apollo/"), "Apollo"),
            _ddg_result("https://NASA.gov/apollo#crew", "Apollo again"),
            _ddg_result("//duckduckgo.com/l/?rut=nothing", "Redirect without target"),
            _ddg_result(_redirect("https://duckduckgo.com/about"), "DDG itself"),
            _ddg_result(_redirect("https://en.wikipedia.org/wiki/Apollo_11"), "Wiki"),
            _ddg_result("https://example.org/moon", "Moon"),
        ]
    )
    results = parse_duckduckgo_html(html, limit=5)
    assert [item["url"] for item in results] == [
        "https://nasa.gov/apollo/",
        "https://en.wikipedia.org/wiki/Apollo_11",
        "https://example.org/moon",
    ]
    assert results[0]["title"] == "Apollo"


def test_duckduckgo_limit_counts_unique_results():
    html = "".join(
        [_ddg_result("https://a.example/x/") for _ in range(3)]
        + [_ddg_result("https://b.example/y"), _ddg_result("https://c.example/z")]
    )
    results = parse_duckduckgo_html(html, limit=2)
    assert [item["url"] for item in results] == ["https://a.example/x/", "https://b.example/y"]


def test_api_backends_dedupe_urls(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    body = {
        "results": [
            {"url": "https://example.com/a", "title": "A", "content": "1"},
            {"url": "https://EXAMPLE.com/a/", "title": "A dup", "content": "2"},
            {"url": "", "title": "empty", "content": ""},
            {"url": "https://example.com/b", "title": "B", "content": "3"},
        ]
    }
    monkeypatch.setattr(search_mod, "_post_json", lambda url, payload, headers: body)
    urls = [item["url"] for item in search_mod.search("q", limit=5, backend="tavily")]
    assert urls == ["https://example.com/a", "https://example.com/b"]

    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    brave = {"web": {"results": [
        {"url": "https://example.com/a#x", "title": "A", "description": "1"},
        {"url": "https://example.com/a", "title": "A dup", "description": "2"},
    ]}}
    monkeypatch.setattr(search_mod, "_get", lambda url, headers=None: json.dumps(brave))
    urls = [item["url"] for item in search_mod.search("q", limit=5, backend="brave")]
    assert urls == ["https://example.com/a#x"]

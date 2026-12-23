import json

from vfc import search as search_mod
from vfc.search import html_to_text, parse_duckduckgo_html

TITLE = "Shop <template>news</template> today"


def test_duckduckgo_title_and_snippet_keep_words_in_hiding_tags():
    html = (
        '<div class="result"><a rel="nofollow" class="result__a" href="https://a.example/x">'
        f"{TITLE}</a>"
        '<a class="result__snippet" href="https://a.example/x">Read <dialog>more</dialog> '
        "and <b hidden>all</b> of it</a></div>"
    )
    (result,) = parse_duckduckgo_html(html, limit=5)
    assert result["title"] == "Shop news today"
    assert result["snippet"] == "Read more and all of it"


def test_brave_title_keeps_words_in_hiding_tags(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    body = {"web": {"results": [{"url": "https://a.example/x", "title": TITLE, "description": "<template>x"}]}}
    monkeypatch.setattr(search_mod, "_get", lambda url, headers=None: json.dumps(body))
    (result,) = search_mod.search("q", limit=5, backend="brave")
    assert result["title"] == "Shop news today"
    assert result["snippet"] == "x"


def test_page_with_same_markup_still_drops_hidden_text():
    assert html_to_text(TITLE) == "Shop today"
    assert html_to_text(f"<p>{TITLE}</p>") == "Shop today"

"""A source URL of only spaces or line breaks counts as no URL."""

import pytest

from vfc.report import NO_LINK_NOTE, render_html, render_markdown
from vfc.search import dedupe_results

BLANK = ["", "   ", "\t\n"]
QUOTE = "The bridge was opened to traffic in 1932 after six years of work."


def _report(url, title):
    return {
        "input": "talk.mp4",
        "claims": [
            {
                "text": "The bridge opened in 1932.",
                "start": 3.0,
                "end": 5.0,
                "transcript_span": "the bridge opened in 1932",
                "verdict": "supported",
                "confidence": 0.8,
                "reasoning": "The page says so.",
                "evidence": [{"url": url, "title": title, "quote": QUOTE}],
            }
        ],
    }


def _md_source_line(md):
    lines = md.splitlines()
    return lines[lines.index("Sources:") + 2]


def _html_source(page):
    start = page.index("<blockquote>")
    return page[start : page.index("</blockquote>", start)]


@pytest.mark.parametrize("url", BLANK)
def test_markdown_shows_the_title_alone(url):
    assert _md_source_line(render_markdown(_report(url, "Bridge history"))) == "- Bridge history"


@pytest.mark.parametrize("url", BLANK)
def test_markdown_without_title_or_url_has_no_empty_code_span(url):
    line = _md_source_line(render_markdown(_report(url, "")))
    assert line == f"- {NO_LINK_NOTE}"
    assert "`" not in line


@pytest.mark.parametrize("url", BLANK)
def test_html_shows_the_title_alone(url):
    source = _html_source(render_html(_report(url, "Bridge history")))
    assert '<p dir="auto">Bridge history</p>' in source
    assert "<bdi>" not in source and "<a " not in source


@pytest.mark.parametrize("url", BLANK)
def test_html_without_title_or_url_says_so(url):
    source = _html_source(render_html(_report(url, "")))
    assert f'<p dir="auto">{NO_LINK_NOTE}</p>' in source


def test_real_urls_are_unchanged():
    md = render_markdown(_report("https://example.org/b", "Bridge"))
    assert _md_source_line(md) == "- [Bridge](<https://example.org/b>)"
    assert '<a href="https://example.org/b">Bridge</a>' in render_html(_report("https://example.org/b", "Bridge"))
    md = render_markdown(_report("file.txt", "Bridge"))
    assert _md_source_line(md) == "- Bridge (`file.txt`)"


@pytest.mark.parametrize("url", ["   ", "\t\n", " 　 "])
def test_search_result_with_blank_url_takes_no_slot(url):
    results = [{"url": url, "title": "blank"}, {"url": "https://example.org/a", "title": "real"}]
    assert [item["title"] for item in dedupe_results(results, limit=1)] == ["real"]

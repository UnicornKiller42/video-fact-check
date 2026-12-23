"""A source title that starts its list item in report.md stays plain text.

Without a web link the title starts the line after "- ", where "1. Intro"
or "- Notes" would render as a list nested in the item.
"""

import pytest

from vfc.report import render_markdown

PDF = "file:///talks/notes.pdf"
WEB = "https://example.test/page"


def _report(url, title):
    return {
        "input": "talk.mp4",
        "claims": [
            {
                "text": "Claim.",
                "start": 0,
                "end": 1,
                "verdict": "supported",
                "evidence": [{"url": url, "title": title}],
            }
        ],
    }


def _md_source_line(md):
    lines = md.splitlines()
    return lines[lines.index("Sources:") + 2]


BLOCK_STARTS = [
    ("1. Intro", "1\\. Intro"),
    ("2023) The year", "2023\\) The year"),
    ("- Notes", "\\- Notes"),
    ("+ 12 percent", "\\+ 12 percent"),
    ("-", "\\-"),
    ("=====", "\\====="),
    ("* Starred", "\\* Starred"),
    ("# Heading", "\\# Heading"),
    ("> Quoted", "\\> Quoted"),
]


@pytest.mark.parametrize("title, shown", BLOCK_STARTS)
def test_title_alone_does_not_start_a_block(title, shown):
    md = render_markdown(_report("", title))
    assert _md_source_line(md) == f"- {shown}"


@pytest.mark.parametrize("title, shown", BLOCK_STARTS)
def test_title_with_non_web_url_does_not_start_a_block(title, shown):
    md = render_markdown(_report(PDF, title))
    assert _md_source_line(md) == f"- {shown} (`{PDF}`)"


def test_title_with_web_url_stays_link_text():
    # Link text is inline, so "1. Intro" inside [...] is no list.
    md = render_markdown(_report(WEB, "1. Intro"))
    assert _md_source_line(md) == f"- [1. Intro](<{WEB}>)"
    md = render_markdown(_report(WEB, "- Notes"))
    assert _md_source_line(md) == f"- [- Notes](<{WEB}>)"


@pytest.mark.parametrize("url", ["", PDF])
def test_normal_title_unchanged(url):
    md = render_markdown(_report(url, "Apollo program 1969. Moon landing"))
    line = _md_source_line(md)
    assert line.startswith("- Apollo program 1969. Moon landing")

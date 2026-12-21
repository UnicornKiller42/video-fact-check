"""A very long word or URL in report.html wraps inside the page column."""

import re

from vfc.report import render_html

LONG_URL = "https://example.com/" + "a" * 300
LONG_WORD = "Donaudampfschifffahrtsgesellschaft" * 8


def _report():
    return {
        "input": "talk.mp3",
        "claims": [
            {
                "text": LONG_WORD,
                "transcript_span": LONG_WORD,
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": 0.5,
                "reasoning": LONG_WORD,
                # No title, so the link text is the whole URL.
                "evidence": [{"url": LONG_URL, "title": "", "quote": LONG_WORD}],
            }
        ],
        "skipped_claims": [],
    }


def _rule(page: str, selector: str) -> str:
    match = re.search(r"(?m)^\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", page)
    assert match, selector
    return match.group(1)


def test_long_words_and_urls_break_instead_of_widening_the_page():
    # Without a wrap rule a 300-letter URL or word runs past the 42rem
    # column, so the page scrolls sideways on a phone.
    page = render_html(_report())
    assert LONG_URL in page and LONG_WORD in page
    body = _rule(page, "body")
    assert "overflow-wrap: anywhere" in body

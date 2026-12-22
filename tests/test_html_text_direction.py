"""Arabic, Hebrew or Persian text in report.html runs right to left."""

import re

from vfc.report import render_html

ARABIC = "انخفضت البطالة بنسبة 5٪."


def _report():
    return {
        "input": "talk.mp3",
        "claims": [
            {
                "text": ARABIC,
                "transcript_span": ARABIC,
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": 0.5,
                "reasoning": ARABIC,
                "evidence": [
                    {"url": "https://example.com/a", "title": ARABIC, "quote": ARABIC}
                ],
            }
        ],
        "skipped_claims": [{"text": ARABIC, "reason": "no_time"}],
    }


def test_text_from_the_video_and_pages_sets_its_own_direction():
    # In the English page, "dir" would otherwise be left to right: the
    # final "." and "5٪" of an Arabic sentence end up on the wrong side.
    page = render_html(_report())
    holders = re.findall(r"<(\w+)([^>]*)>(?:<a [^>]*>)?" + re.escape(ARABIC), page)
    assert len(holders) == 6
    for tag, attrs in holders:
        assert 'dir="auto"' in attrs, tag


def test_the_rest_of_the_page_stays_left_to_right():
    page = render_html(_report())
    assert '<html lang="en" dir="ltr">' in page
    assert '<p class="disclaimer">' in page


HEBREW_FILE = "שיחה (חלק א).mp4"


def test_values_inside_english_sentences_are_isolated():
    # In "Input: שיחה (חלק א)" the closing ")" took the page's direction and
    # showed at the far end of the line; <bdi> keeps the value whole.
    report = _report()
    report["input"] = HEBREW_FILE
    report["claims"][0]["evidence"] = [{"url": "notes/" + HEBREW_FILE, "title": ARABIC, "quote": ARABIC}]
    page = render_html(report)
    assert f'<p class="meta">Input: <bdi>{HEBREW_FILE}</bdi></p>' in page
    assert f'<p dir="auto">{ARABIC} (<bdi>notes/{HEBREW_FILE}</bdi>)</p>' in page

"""A source quote over several lines keeps its line breaks in report.html."""

from vfc.report import render_html, render_markdown


def _report(quote):
    return {
        "input": "talk.mp3",
        "claims": [
            {
                "text": "Turnout rose.",
                "transcript_span": "turnout rose",
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": 0.8,
                "reasoning": "The table says so.",
                "evidence": [{"url": "https://example.test/a", "title": "Results", "quote": quote}],
            }
        ],
    }


def test_quote_lines_are_not_run_together():
    # Markdown keeps each line of the quote; HTML folded "2019: 61%" and
    # "2023: 68%" into one line, so the figures read as "61% 2023".
    quote = "2019: 61%\n2023: 68%\r\n<b>2024</b>: 70%"
    page = render_html(_report(quote))
    assert "2019: 61%<br>2023: 68%<br>&lt;b&gt;2024&lt;/b&gt;: 70%" in page
    md = render_markdown(_report(quote))
    assert "  > 2019: 61%\n  > 2023: 68%" in md


def test_one_line_quote_has_no_break():
    page = render_html(_report("Turnout was 68%."))
    assert '<p dir="auto">Turnout was 68%.</p>' in page
    assert "<br>" not in page


def test_blank_lines_give_one_gap_and_none_at_the_ends():
    # Markdown drops blank quote lines at either end and shows a run of them
    # as one gap; HTML gave an empty first line and a gap per blank line.
    quote = "\n2019: 61%\n\n \n\n2023: 68%\n\n"
    page = render_html(_report(quote))
    assert '<p dir="auto">2019: 61%<br><br>2023: 68%</p>' in page
    page = render_html(_report("2019: 61%\r\r2023: 68%"))
    assert '<p dir="auto">2019: 61%<br><br>2023: 68%</p>' in page

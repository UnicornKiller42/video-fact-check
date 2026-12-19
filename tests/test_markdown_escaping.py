import re

from vfc.report import render_markdown


def _raw_tags(md):
    """Angle brackets without a backslash in front, other than <https://...> autolinks."""
    return re.findall(r"(?<!\\)<(?!https?://)", md)


def _report(**claim):
    base = {
        "text": "Claim.",
        "transcript_span": "span",
        "start": 1.0,
        "end": 2.0,
        "verdict": "supported",
        "confidence": 0.5,
        "evidence": [],
    }
    base.update(claim)
    return {"input": "talk.mp3", "claims": [base]}


def test_html_in_transcript_text_is_not_raw_html():
    md = render_markdown(
        _report(
            text="<script>alert(1)</script> said so",
            transcript_span="<img src=x onerror=alert(1)>",
            reasoning="see <b>this</b>",
        )
    )
    assert _raw_tags(md) == []
    assert "## 1. \\<script\\>alert(1)\\</script\\> said so" in md
    assert "- Transcript: “\\<img src=x onerror=alert(1)\\>”" in md


def test_link_syntax_in_claim_text_is_not_a_link():
    md = render_markdown(_report(text="[click here](javascript:alert(1))"))
    assert "[click here](javascript" not in md
    assert "\\[click here\\](javascript:alert(1))" in md


def test_quote_from_a_page_is_escaped_inside_the_blockquote():
    report = _report(
        evidence=[{"url": "https://example.test/a", "quote": "<iframe src=//x>\n![i](//x.png)"}]
    )
    md = render_markdown(report)
    assert _raw_tags(md) == []
    assert "  > \\<iframe src=//x\\>\n  > !\\[i\\](//x.png)" in md


def test_emphasis_and_backslashes_are_shown_as_typed():
    md = render_markdown(_report(text="2*3 and a_b_c and C:\\path"))
    assert "## 1. 2\\*3 and a\\_b\\_c and C:\\\\path" in md


def test_plain_text_is_unchanged():
    md = render_markdown(_report(text="Twelve astronauts walked on the Moon."))
    assert "## 1. Twelve astronauts walked on the Moon." in md

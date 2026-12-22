import pytest

from vfc.report import render_markdown


def _report(span):
    return {
        "input": "talk.mp3",
        "claims": [
            {
                "text": "Claim.",
                "transcript_span": span,
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": 0.5,
                "evidence": [],
            }
        ],
    }


# "Awww..." or "Ewww.." in a transcript matched the bare-link pattern as
# "www..", which was trimmed to "www" and written as "<www>": raw HTML in
# report.md, so the word vanished when the report was shown.
@pytest.mark.parametrize(
    "span, shown",
    [
        ("Awww... that is cute", "Awww... that is cute"),
        ("Ewww.. gross", "Ewww.. gross"),
        ("www... what", "www... what"),
    ],
)
def test_www_word_with_trailing_dots_is_plain_text(span, shown):
    md = render_markdown(_report(span))
    assert "<www>" not in md
    assert f"- Transcript: “{shown}”" in md


def test_real_www_link_is_still_a_link():
    md = render_markdown(_report("see www.example.org."))
    assert "<https://www.example.org>." in md

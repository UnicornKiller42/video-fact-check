import pytest

from vfc.report import render_markdown


def _report(reasoning):
    return {
        "input": "talk.mp3",
        "claims": [
            {
                "text": "Claim.",
                "transcript_span": "span",
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": 0.5,
                "reasoning": reasoning,
                "evidence": [],
            }
        ],
    }


# Models often put a URL in backticks. The closing backtick was taken into
# the bare link, so report.md linked "https://example.org/page%60", a page
# that does not exist, instead of the one the model named.
@pytest.mark.parametrize(
    "reasoning, link",
    [
        ("See `https://example.org/page` for details.", "<https://example.org/page>"),
        ("Per `www.example.org/a`.", "<https://www.example.org/a>"),
    ],
)
def test_backtick_after_a_bare_link_is_not_part_of_it(reasoning, link):
    md = render_markdown(_report(reasoning))
    assert "%60" not in md
    assert f"\\`{link}\\`" in md


def test_backtick_inside_a_link_is_still_encoded():
    md = render_markdown(_report("See https://example.org/a`b now."))
    assert "<https://example.org/a%60b>" in md

from vfc.report import render_markdown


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


def test_dollar_amounts_are_not_math():
    # GitHub shows "$5-$10" as math: "5-" in italics, the dollar signs gone.
    md = render_markdown(
        _report(
            text="Tickets cost $5-$10 each",
            transcript_span="between $5 and $10",
            reasoning="Prices of $$20$$ were quoted",
            evidence=[
                {
                    "url": "https://example.com/p",
                    "title": "Prices from $5 to $10",
                    "quote": "It costs $5 to $10.",
                }
            ],
        )
    )
    assert "## 1. Tickets cost \\$5-\\$10 each" in md
    assert "“between \\$5 and \\$10”" in md
    assert "Prices of \\$\\$20\\$\\$ were quoted" in md
    assert "[Prices from \\$5 to \\$10](<https://example.com/p>)" in md
    assert "  > It costs \\$5 to \\$10." in md


def test_dollar_in_a_bare_link_is_not_escaped():
    md = render_markdown(_report(text="See https://example.com/a$b for $5"))
    assert "<https://example.com/a$b> for \\$5" in md

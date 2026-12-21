from vfc.report import DISCLAIMER, render_html, render_json, render_markdown

REPORT = {
    "input": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "video_id": "dQw4w9WgXcQ",
    "claims": [
        {
            "text": "Twelve astronauts walked on the Moon.",
            "transcript_span": "landed twelve astronauts on the Moon",
            "start": 12.0,
            "end": 18.2,
            "verdict": "supported",
            "confidence": 0.82,
            "reasoning": "Matches the fetched NASA passage.",
            "evidence": [
                {
                    "url": "https://example.test/apollo",
                    "quote": "twelve astronauts walked on the Moon",
                    "title": "Apollo",
                }
            ],
        },
        {
            "text": "The program cost one dollar.",
            "transcript_span": "cost 25 billion dollars.",
            "start": 40.0,
            "end": 44.0,
            "verdict": "contradicted",
            "confidence": 0.7,
            "reasoning": "The page states about 25.4 billion dollars.",
            "evidence": [],
        },
    ],
}


def test_html_has_verdict_colors_and_youtube_link():
    html = render_html(REPORT)
    # Each badge has its own verdict's colour. The class name alone is no
    # check: it is there even when every badge is drawn grey.
    assert '<span class="badge" style="background:#1b7f4a">supported</span>' in html
    assert '<span class="badge" style="background:#b42318">contradicted</span>' in html
    assert "t=12s" in html
    assert "twelve astronauts walked on the Moon" in html
    assert "https://example.test/apollo" in html
    assert "contradicted" in html


def test_markdown_and_json_round_trip_fields():
    md = render_markdown(REPORT)
    assert "Twelve astronauts walked on the Moon." in md
    assert "supported" in md
    assert "https://example.test/apollo" in md
    data = render_json(REPORT)
    assert data["claims"][0]["verdict"] == "supported"
    assert data["claims"][0]["start"] == 12.0
    assert data["disclaimer"] == DISCLAIMER
    assert DISCLAIMER in md
    assert DISCLAIMER in render_html(REPORT)


def test_disclaimer_when_no_claims():
    empty = {"input": "clip.mp4", "claims": []}
    assert DISCLAIMER in render_html(empty)
    assert DISCLAIMER in render_markdown(empty)
    assert render_json(empty)["disclaimer"] == DISCLAIMER
    assert render_json(empty)["claims"] == []


def _md_with(url, quote, source="clip.mp4"):
    report = {
        "input": source,
        "claims": [
            {
                "text": "Claim.",
                "start": 0,
                "end": 1,
                "verdict": "supported",
                "evidence": [{"url": url, "quote": quote}],
            }
        ],
    }
    return render_markdown(report)


def test_markdown_link_survives_parens_and_spaces():
    url = "https://en.wikipedia.org/wiki/Apollo_(program) x"
    md = _md_with(url, "")
    assert f"[{url}]({url})" not in md
    assert "<https://en.wikipedia.org/wiki/Apollo_(program)%20x>" in md


def test_markdown_multiline_quote_stays_in_blockquote():
    md = _md_with("https://example.test/a", "line one\n# not a heading\nline three")
    assert "  > line one\n  > \\# not a heading\n  > line three" in md
    assert "\n# not a heading" not in md


def test_markdown_input_with_backtick_uses_longer_fence():
    md = _md_with("https://example.test/a", "", source="my`clip.mp4")
    assert "Input: `` my`clip.mp4 ``" in md


def test_non_http_source_urls_are_not_linked():
    bad = {
        "input": "clip.mp4",
        "claims": [
            {
                "text": "x",
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "evidence": [
                    {"url": "javascript:alert(1)", "quote": "q", "title": "Evil"},
                    {"url": "data:text/html,<script>alert(1)</script>", "quote": "q"},
                    {"url": "https://example.test/ok", "quote": "q", "title": "Ok"},
                ],
            }
        ],
    }
    page = render_html(bad)
    assert 'href="javascript:' not in page
    assert 'href="data:' not in page
    assert "<script>" not in page
    assert 'href="https://example.test/ok"' in page
    md = render_markdown(bad)
    assert "<javascript:" not in md
    assert "<data:" not in md
    assert "`javascript:alert(1)`" in md
    assert "<https://example.test/ok>" in md


def test_markdown_multiline_text_stays_inside_its_list_item():
    report = {
        "input": "talk.mp3",
        "claims": [
            {
                "text": "Twelve astronauts\nwalked on the Moon.",
                "transcript_span": "landed twelve\nastronauts",
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": 0.8,
                "reasoning": "The NASA page lists the crews.\n\n# All twelve are named there.",
                "evidence": [],
            }
        ],
    }
    md = render_markdown(report)
    assert "## 1. Twelve astronauts walked on the Moon." in md
    assert "- Transcript: “landed twelve astronauts”" in md
    assert "- Why: The NASA page lists the crews. \\# All twelve are named there." in md
    assert "\n# All twelve" not in md

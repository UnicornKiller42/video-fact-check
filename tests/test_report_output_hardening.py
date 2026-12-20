from vfc.report import render_html, render_markdown


def _claim(**extra):
    claim = {"text": "Claim.", "start": 1.0, "end": 2.0, "verdict": "supported", "evidence": []}
    claim.update(extra)
    return claim


def test_line_breaks_in_input_stay_inside_the_code_span():
    md = render_markdown(
        {"input": "x\n\n# Pwned\n\n[click](javascript:alert(1))", "claims": [_claim()]}
    )
    assert "\n# Pwned" not in md
    assert "Input: `x # Pwned [click](javascript:alert(1))`" in md


def test_line_breaks_in_a_non_web_source_url_stay_inside_the_code_span():
    url = "ftp://a\n\n<script>alert(1)</script>\n| a | b |\n|---|---|"
    md = render_markdown(
        {"input": "talk.mp3", "claims": [_claim(evidence=[{"url": url, "quote": "q"}])]}
    )
    assert "\n<script>" not in md
    assert "\n|---|" not in md
    assert "- `ftp://a <script>alert(1)</script> | a | b | |---|---|`" in md


def test_spaces_in_input_path_are_kept_for_copying():
    md = render_markdown({"input": "/tmp/My  Videos/a\tb.mp4", "claims": [_claim()]})
    assert "Input: `/tmp/My  Videos/a\tb.mp4`" in md


def test_skipped_claims_do_not_start_nested_blocks():
    report = {
        "input": "talk.mp3",
        "claims": [],
        "skipped_claims": ["+ 12 percent", "1969. That year", "---", "  indented\nnext"],
    }
    md = render_markdown(report)
    assert "- \\+ 12 percent" in md
    assert "- 1969\\. That year" in md
    assert "- \\---" in md
    assert "- indented next" in md


def test_hostile_strings_are_escaped_in_html():
    page = render_html(
        {
            "input": "</title><script>alert(1)</script>",
            "skipped_claims": ["</style><script>x</script>"],
            "claims": [
                _claim(
                    verdict='x" onmouseover="alert(1)',
                    text="</script>",
                    evidence=[
                        {"url": "javascript:alert(1)", "title": "t", "quote": "q"},
                        {"url": " data:text/html,<b>x</b>", "title": "", "quote": "q"},
                        {"url": 'https://a.org/"><script>', "title": "<b>", "quote": "q"},
                    ],
                )
            ],
        }
    )
    assert "<script>" not in page
    assert 'href="javascript' not in page and 'href=" data' not in page
    assert '" onmouseover' not in page
    assert 'href="https://a.org/&quot;&gt;&lt;script&gt;"' in page

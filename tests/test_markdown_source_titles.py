"""Sources in report.md show their page title as link text when there is one."""
from vfc.report import render_html, render_markdown


def _report(evidence):
    return {
        "input": "clip.mp4",
        "claims": [
            {
                "text": "Claim.",
                "start": 0,
                "end": 1,
                "verdict": "supported",
                "evidence": evidence,
            }
        ],
    }


def _source_lines(md):
    start = md.index("Sources:")
    end = md.index("Verdicts are model judgments")
    return [line for line in md[start:end].splitlines() if line.startswith("- ")]


def test_title_is_link_text():
    md = render_markdown(_report([{"url": "https://example.test/apollo", "title": "Apollo program"}]))
    assert _source_lines(md) == ["- [Apollo program](<https://example.test/apollo>)"]


def test_missing_or_blank_title_falls_back_to_bare_url():
    md = render_markdown(
        _report(
            [
                {"url": "https://example.test/a"},
                {"url": "https://example.test/b", "title": "  \n "},
                {"url": "https://example.test/c", "title": None},
            ]
        )
    )
    assert _source_lines(md) == [
        "- <https://example.test/a>",
        "- <https://example.test/b>",
        "- <https://example.test/c>",
    ]


def test_title_equal_to_url_shows_bare_url():
    url = "https://example.test/a_b?x=1&y=2"
    md = render_markdown(_report([{"url": url, "title": f" {url} "}]))
    assert _source_lines(md) == [f"- <{url}>"]
    page = render_html(_report([{"url": url, "title": url}]))
    assert '<a href="https://example.test/a_b?x=1&amp;y=2">https://example.test/a_b?x=1&amp;y=2</a>' in page


def test_markdown_special_characters_in_title_stay_plain_text():
    md = render_markdown(
        _report(
            [
                {
                    "url": "https://example.test/x",
                    "title": "a] | b *c* [d](javascript:alert(1)) <img src=x> _e_ #f &amp; `g` ~h~ \\",
                }
            ]
        )
    )
    assert _source_lines(md) == [
        "- [a\\] \\| b \\*c\\* \\[d\\](javascript:alert(1)) \\<img src=x\\> "
        "\\_e\\_ \\#f \\&amp; \\`g\\` \\~h\\~ \\\\](<https://example.test/x>)"
    ]


def test_link_in_title_is_not_a_nested_link():
    md = render_markdown(
        _report([{"url": "https://example.test/x", "title": "See https://other.test/a_b now"}])
    )
    # A link inside link text breaks the outer link, and the title would pass
    # for the link's address, so the source's own URL is shown instead.
    assert _source_lines(md) == ["- <https://example.test/x>"]


def test_title_showing_another_address_does_not_hide_the_url():
    titles = [
        "https://www.nasa.gov/apollo",
        "Apollo 11 record: http://www.nasa.gov/apollo",
        "www.nasa.gov",
        "WWW.NASA.GOV - Apollo",
    ]
    evidence = [{"url": "https://evil.example.test/x", "title": title} for title in titles]
    md = render_markdown(_report(evidence))
    assert _source_lines(md) == ["- <https://evil.example.test/x>"] * len(titles)
    page = render_html(_report(evidence))
    assert "nasa" not in page.lower()
    assert page.count(
        '<a href="https://evil.example.test/x">https://evil.example.test/x</a>'
    ) == len(titles)


def test_title_with_words_like_links_stays():
    evidence = [
        {"url": "https://example.test/a", "title": "Awww... the Moon"},
        {"url": "https://example.test/b", "title": "Mail press@example.test"},
        {"url": "https://example.test/c", "title": "nasa.gov Apollo"},
    ]
    md = render_markdown(_report(evidence))
    assert _source_lines(md) == [
        "- [Awww... the Moon](<https://example.test/a>)",
        "- [Mail press@example.test](<https://example.test/b>)",
        "- [nasa.gov Apollo](<https://example.test/c>)",
    ]


def test_multiline_title_stays_on_one_line():
    md = render_markdown(_report([{"url": "https://example.test/x", "title": "Line one\n# Line two"}]))
    assert _source_lines(md) == ["- [Line one \\# Line two](<https://example.test/x>)"]
    assert "\n# Line two" not in md


def test_titled_link_keeps_parens_and_spaces_in_url():
    md = render_markdown(
        _report([{"url": "https://en.wikipedia.org/wiki/Apollo_(program) x<y>", "title": "Apollo"}])
    )
    assert _source_lines(md) == ["- [Apollo](<https://en.wikipedia.org/wiki/Apollo_(program)%20x%3Cy%3E>)"]


def test_titled_non_web_url_is_not_linked():
    md = render_markdown(_report([{"url": "javascript:alert(1)", "title": "Evil *x*"}]))
    assert _source_lines(md) == ["- Evil \\*x\\* (`javascript:alert(1)`)"]


def test_quote_still_follows_titled_source():
    md = render_markdown(
        _report([{"url": "https://example.test/x", "title": "T", "quote": "twelve astronauts"}])
    )
    assert "- [T](<https://example.test/x>)\n  > twelve astronauts\n" in md


def test_html_blank_title_falls_back_to_url():
    page = render_html(
        _report(
            [
                {"url": "https://example.test/a", "title": " \n"},
                {"url": "javascript:alert(1)", "title": " "},
            ]
        )
    )
    assert '<a href="https://example.test/a">https://example.test/a</a>' in page
    assert '<p dir="auto">javascript:alert(1)</p>' in page
    assert '<p dir="auto"> (javascript' not in page

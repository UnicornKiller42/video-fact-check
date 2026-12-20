"""Edge cases for the run summary, empty sources, source titles, evidence
URL matching and span matching."""

import json

import pytest

import vfc.pipeline as pipeline
from vfc.claims import parse_claims
from vfc.report import render_html, render_markdown, summary_line
from vfc.timestamps import span_bounds, span_in_text
from test_source_titles import run_with  # noqa: F401  (pytest fixture)


# Run summary


def test_summary_counts_unknown_and_missing_verdicts_as_unverifiable():
    report = {"claims": [{"verdict": "maybe"}, {"verdict": None}, {}, {"verdict": ""}]}
    assert summary_line(report) == (
        "Checked 4 claims: 0 supported, 0 contradicted, 0 misleading, 4 unverifiable."
    )


@pytest.mark.parametrize("report", [{}, {"claims": None}, {"claims": []}])
def test_summary_without_claims_list_says_none_found(report):
    assert summary_line(report) == "No checkable claims found."


# Empty sources


def _claim(text, evidence):
    return {
        "text": text,
        "start": 1.0,
        "end": 2.0,
        "transcript_span": text,
        "verdict": "unverifiable",
        "confidence": 0.0,
        "reasoning": "",
        "evidence": evidence,
    }


@pytest.mark.parametrize("evidence", [None, []])
def test_claim_with_no_evidence_gets_the_note_in_both_reports(evidence):
    report = {"input": "talk.mp4", "claims": [_claim("The sky is green.", evidence)]}
    assert "No verified source quote." in render_markdown(report)
    assert "No verified source quote." in render_html(report)


def test_note_appears_only_under_the_claim_without_sources():
    source = {"url": "https://example.test/a", "title": "A", "quote": "the sky is blue"}
    report = {
        "input": "talk.mp4",
        "claims": [_claim("The sky is blue.", [source]), _claim("The sky is green.", [])],
    }
    md = render_markdown(report)
    assert md.count("No verified source quote.") == 1
    assert md.index("The sky is green") < md.index("No verified source quote.")
    assert render_html(report).count("No verified source quote.") == 1


# Source titles


def test_search_title_with_newlines_and_brackets_is_one_plain_line(run_with):  # noqa: F811
    url = "https://www.example.test/apollo"
    evidence, _ = run_with(
        [{"url": url, "title": "Apollo [11]\n  landing\t(1969)"}],
        [{"url": url, "quote": "the crew of Apollo 11 landed on the Moon"}],
    )
    assert evidence[0]["title"] == "Apollo [11] landing (1969)"
    md = render_markdown({"input": "clip.mp4", "claims": [_claim("x", evidence)]})
    assert f"- [Apollo \\[11\\] landing (1969)](<{url}>)" in md


def test_whitespace_only_search_title_shows_the_bare_url(run_with):  # noqa: F811
    url = "https://www.example.test/apollo"
    evidence, _ = run_with(
        [{"url": url, "title": " \n\t "}],
        [{"url": url, "quote": "the crew of Apollo 11 landed on the Moon", "title": "NASA"}],
    )
    assert evidence[0]["title"] == ""
    md = render_markdown({"input": "clip.mp4", "claims": [_claim("x", evidence)]})
    assert f"- <{url}>" in md
    assert "NASA" not in md


# Evidence URL matching


def _match(model_url, fetched):
    pages = {url: "page" for url in fetched}
    return pipeline.match_evidence_urls([{"url": model_url, "quote": "q"}], pages)[0]["url"]


@pytest.mark.parametrize(
    "model_url, fetched",
    [
        ("https://example.test/a", ["https://example.test/a/"]),  # slash dropped
        ("https://example.test/", ["https://example.test"]),  # bare host
        ("https://example.test:443/a#top", ["https://example.test/a/"]),
        ("HTTPS://Example.TEST/a/#Top", ["https://example.test/a"]),
    ],
)
def test_url_differing_only_in_slash_fragment_port_or_host_case_is_the_fetched_page(
    model_url, fetched
):
    assert _match(model_url, fetched) == fetched[0]


def test_path_case_still_names_another_page():
    # Paths are case-sensitive on most servers.
    assert _match("https://example.test/Apollo", ["https://example.test/apollo"]) == (
        "https://example.test/Apollo"
    )


def test_evidence_without_a_url_is_left_alone():
    evidence = [{"quote": "q"}, {"url": None, "quote": "q"}]
    assert pipeline.match_evidence_urls(evidence, {"https://example.test/a": "p"}) == evidence


# Span matching

TEXT = "He said “NASA spent 1,000,000 dollars” on 2,500 tests and 12,5 kilos."
TRANSCRIPT = {
    "text": TEXT,
    "words": [
        {"word": word, "start": float(i), "end": i + 0.5} for i, word in enumerate(TEXT.split())
    ],
}


@pytest.mark.parametrize(
    "span",
    [
        '"NASA spent 1,000,000 dollars"',
        "‘nasa spent 1,000,000 dollars’",
        "NASA spent 1000000 dollars",  # thousands separator dropped
        "on 2500 tests",
    ],
)
def test_span_with_other_quotes_or_without_thousands_separators_matches(span):
    assert span_in_text(span, TEXT)


@pytest.mark.parametrize(
    "span",
    [
        "NASA spent 1000 dollars",
        "on 250 tests",
        "and 125 kilos",  # a decimal comma is not a thousands separator
        "NASA spent 100,0000 dollars",
    ],
)
def test_span_with_another_figure_does_not_match(span):
    assert not span_in_text(span, TEXT)


def test_claim_whose_span_drops_thousands_separators_keeps_word_times():
    raw = json.dumps(
        {
            "claims": [
                {
                    "text": "NASA spent a million dollars.",
                    "transcript_span": "NASA spent 1000000 dollars",
                    "start": 40,
                    "end": 41,
                }
            ]
        }
    )
    claims = parse_claims(raw, TRANSCRIPT)
    assert len(claims) == 1
    assert (claims[0].start, claims[0].end) == (2.0, 5.5)
    assert span_bounds(TRANSCRIPT["words"], "2500 tests") == (7.0, 8.5)

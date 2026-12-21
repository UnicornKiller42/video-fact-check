import json

from vfc.claims import parse_claims
from vfc.report import render_html, render_markdown, summary_line

TEXT_ONLY = {"text": "In 1969 NASA landed twelve astronauts on the Moon.", "words": []}
NOT_FOUND = {"text": "People landed on Mars.", "transcript_span": "landed on Mars"}
NO_QUOTE = {"text": "The mission cost 25 billion dollars."}
NO_TIME = {"text": "NASA landed in 1969.", "transcript_span": "In 1969 NASA landed"}


def _skipped(*items):
    skipped: list[dict] = []
    parse_claims(json.dumps({"claims": list(items)}), TEXT_ONLY, skipped=skipped)
    return skipped


def test_each_skipped_claim_gets_its_reason():
    assert _skipped(NOT_FOUND, NO_QUOTE, NO_TIME) == [
        {"text": NOT_FOUND["text"], "reason": "quote_not_found"},
        {"text": NO_QUOTE["text"], "reason": "no_quote"},
        {"text": NO_TIME["text"], "reason": "no_time"},
    ]


def test_quote_without_claim_text_is_named_by_its_quote():
    assert _skipped({"transcript_span": "landed twelve"}) == [
        {"text": "landed twelve", "reason": "no_text"}
    ]


def test_single_reason_is_stated():
    report = {"input": "a.mp3", "claims": [], "skipped_claims": _skipped(NO_QUOTE)}
    line = summary_line(report)
    assert "1 claim was left out: the model gave no quote from the transcript." in line
    assert "not in the transcript" not in line
    assert "no quote" in render_markdown(report)
    assert "Left out because" not in render_markdown(report)
    assert "no quote" in render_html(report)


def test_several_reasons_are_grouped():
    report = {
        "input": "a.mp3",
        "claims": [],
        "skipped_claims": _skipped(NO_TIME, NOT_FOUND, NO_QUOTE, dict(NOT_FOUND, text="Also Mars.")),
    }
    line = summary_line(report)
    assert (
        "4 claims were left out: 2 because the quoted words are not in the transcript; "
        "1 because the model gave no quote from the transcript; "
        "1 because no time in the video was found for the quoted words."
    ) in line
    md = render_markdown(report)
    first = md.index("Left out because the quoted words are not in the transcript:")
    assert first < md.index("- People landed on Mars.") < md.index("- Also Mars.")
    assert md.index("- Also Mars.") < md.index("Left out because the model gave no quote")
    assert md.index("Left out because no time") < md.index("- NASA landed in 1969.")
    page = render_html(report)
    assert page.count("<ul class='empty'>") == 3
    assert "Left out because no time in the video was found for the quoted words:" in page


def test_older_reports_with_plain_text_entries_still_render():
    report = {"input": "a.mp3", "claims": [], "skipped_claims": ["Old claim.", {"text": "Odd."}]}
    assert "2 claims were left out: the quoted words are not in the transcript." in summary_line(report)
    assert "Old claim" in render_markdown(report)
    assert "Odd." in render_html(report)


def test_unknown_reason_is_shown_as_words():
    report = {"claims": [], "skipped_claims": [{"text": "X.", "reason": "model_refused"}]}
    assert "1 claim was left out: model refused." in summary_line(report)


def test_unknown_reason_is_listed_after_the_known_ones():
    report = {
        "claims": [],
        "skipped_claims": [
            {"text": "X.", "reason": "model_refused"},
            {"text": "Y.", "reason": "no_quote"},
        ],
    }
    assert (
        "2 claims were left out: 1 because the model gave no quote from the transcript; "
        "1 because model refused."
    ) in summary_line(report)

"""A claim merged into a fuller copy was checked, so it is not also left out."""

import json

from vfc.claims import parse_claims
from vfc.report import render_html, render_markdown, summary_line

SENTENCE = "NASA landed on the Moon in July 1969."
TRANSCRIPT = {
    "text": SENTENCE,
    "words": [
        {"word": word, "start": i * 0.5, "end": i * 0.5 + 0.5}
        for i, word in enumerate(SENTENCE.split())
    ],
}
SHORT = {"text": "NASA landed on the Moon.", "transcript_span": "NASA landed on the Moon"}
FULL = {"text": SENTENCE, "transcript_span": "NASA landed on the Moon in July 1969"}
BAD_QUOTE = dict(SHORT, transcript_span="NASA went to the Moon")


def test_copy_of_a_merged_claim_is_not_left_out():
    skipped: list[dict] = []
    reply = json.dumps({"claims": [SHORT, FULL, BAD_QUOTE]})
    claims = parse_claims(reply, TRANSCRIPT, skipped=skipped)
    assert [claim.text for claim in claims] == [SENTENCE]
    assert skipped == []
    report = {
        "input": "clip.mp4",
        "claims": [{**claims[0].to_dict(), "verdict": "supported"}],
        "skipped_claims": skipped,
    }
    assert summary_line(report) == (
        "Checked 1 claim: 1 supported, 0 contradicted, 0 misleading, 0 unverifiable."
    )
    for page in (render_markdown(report), render_html(report)):
        assert "left out" not in page


def test_claim_never_placed_is_still_left_out():
    other = {"text": "People landed on Mars.", "transcript_span": "landed on Mars"}
    skipped: list[dict] = []
    parse_claims(json.dumps({"claims": [SHORT, FULL, other]}), TRANSCRIPT, skipped=skipped)
    assert skipped == [{"text": other["text"], "reason": "quote_not_found"}]

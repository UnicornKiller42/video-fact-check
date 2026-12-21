"""A claim the model repeats but that could not be placed is listed once."""

import json
from pathlib import Path

import vfc.pipeline as pipeline
from vfc.claims import parse_claims
from vfc.report import summary_line

TRANSCRIPT = {
    "text": "NASA landed on the Moon. Later it rained.",
    "words": [
        {"word": "NASA", "start": 0.0, "end": 0.5},
        {"word": "landed", "start": 0.5, "end": 1.0},
        {"word": "on", "start": 1.0, "end": 1.2},
        {"word": "the", "start": 1.2, "end": 1.4},
        {"word": "Moon.", "start": 1.4, "end": 2.0},
    ],
}
KEPT = {"text": "NASA landed on the Moon.", "transcript_span": "NASA landed on the Moon"}
# The quote is in the text but has no timed words, so no time is found.
NO_TIME = {"text": "It rained later.", "transcript_span": "Later it rained"}
NOT_FOUND = {"text": "People landed on Mars.", "transcript_span": "landed on Mars"}


def _skipped(*items):
    skipped: list[dict] = []
    parse_claims(json.dumps({"claims": list(items)}), TRANSCRIPT, skipped=skipped)
    return skipped


def test_same_left_out_claim_is_listed_once():
    assert _skipped(KEPT, NO_TIME, NO_TIME, NOT_FOUND, NOT_FOUND) == [
        {"text": NO_TIME["text"], "reason": "no_time"},
        {"text": NOT_FOUND["text"], "reason": "quote_not_found"},
    ]


def test_repeat_is_compared_like_claim_dedup():
    # Case, spacing and punctuation do not make a different claim...
    loud = dict(NOT_FOUND, text="  people LANDED on   Mars ")
    assert _skipped(NOT_FOUND, loud) == [{"text": NOT_FOUND["text"], "reason": "quote_not_found"}]
    # ...but other words in another order do.
    swapped = dict(NOT_FOUND, text="Mars landed on people.")
    assert len(_skipped(NOT_FOUND, swapped)) == 2


def test_first_reason_is_kept_for_a_repeat():
    no_quote = {"text": NOT_FOUND["text"]}
    assert _skipped(NOT_FOUND, no_quote) == [{"text": NOT_FOUND["text"], "reason": "quote_not_found"}]


def test_claim_that_was_checked_is_not_also_left_out():
    bad_quote = dict(KEPT, transcript_span="NASA went to Mars")
    assert _skipped(bad_quote, KEPT) == []
    assert _skipped(KEPT, bad_quote) == []


def test_reports_count_a_repeated_claim_once(monkeypatch, tmp_path):
    reply = {"claims": [KEPT, NO_TIME, NO_TIME, NOT_FOUND, NOT_FOUND]}
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: TRANSCRIPT)
    monkeypatch.setattr(pipeline, "complete", lambda *args: json.dumps(reply))
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda *a, **k: [])
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    report = pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=5,
        dry_run=False,
        search_choice=None,
    )
    out = tmp_path / "out"
    data = json.loads((out / "report.json").read_text())
    assert [entry["text"] for entry in data["skipped_claims"]] == [
        NO_TIME["text"],
        NOT_FOUND["text"],
    ]
    note = (
        "2 claims were left out: 1 because the quoted words are not in the transcript; "
        "1 because no time in the video was found for the quoted words."
    )
    assert note in summary_line(report)
    for name in ("report.md", "report.html"):
        page = (out / name).read_text()
        assert note in page
        assert page.count(NO_TIME["text"]) == 1
        assert page.count(NOT_FOUND["text"]) == 1

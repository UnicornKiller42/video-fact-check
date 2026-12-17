import json
from pathlib import Path

from vfc.claims import Claim, dedupe_claims, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


def _transcript():
    return json.loads(FIXTURE.read_text())


def test_parse_claims_keeps_span_and_timestamps():
    raw = json.dumps(
        {
            "claims": [
                {
                    "text": "Twelve astronauts landed on the Moon.",
                    "transcript_span": "landed twelve astronauts on the Moon",
                    "start": 1.0,
                    "end": 3.0,
                }
            ]
        }
    )
    claims = parse_claims(raw, _transcript())
    assert len(claims) == 1
    claim = claims[0]
    assert claim.transcript_span == "landed twelve astronauts on the Moon"
    assert claim.start == 1.0
    assert claim.end == 3.0
    assert "opinion" not in claim.text.lower()


def test_parse_claims_drops_span_missing_from_transcript():
    raw = json.dumps(
        {
            "claims": [
                {
                    "text": "Invented fact.",
                    "transcript_span": "this phrase never occurs",
                    "start": 0,
                    "end": 1,
                }
            ]
        }
    )
    assert parse_claims(raw, _transcript()) == []


def test_parse_claims_strips_markdown_fence_and_respects_max():
    raw = """```json
{"claims": [
  {"text": "A", "transcript_span": "In 1969", "start": 0.0, "end": 0.6},
  {"text": "B", "transcript_span": "25 billion dollars.", "start": 4.2, "end": 5.4}
]}
```"""
    claims = parse_claims(raw, _transcript(), max_claims=1)
    assert len(claims) == 1
    assert claims[0].transcript_span == "In 1969"


def test_parse_claims_rejects_opinions():
    raw = json.dumps(
        {
            "claims": [
                {
                    "text": "I think the landing was beautiful.",
                    "transcript_span": "In 1969",
                    "start": 0,
                    "end": 0.6,
                    "kind": "opinion",
                }
            ]
        }
    )
    assert parse_claims(raw, _transcript()) == []


def test_near_duplicate_claims_merge_and_do_not_consume_the_cap():
    raw = json.dumps(
        {
            "claims": [
                {
                    "text": "NASA landed twelve astronauts on the Moon.",
                    "transcript_span": "NASA landed twelve astronauts on the Moon",
                    "start": 0.6,
                    "end": 3.0,
                },
                {
                    "text": "Twelve astronauts landed on the Moon.",
                    "transcript_span": "landed twelve astronauts on the Moon",
                    "start": 1.0,
                    "end": 3.0,
                },
                {
                    "text": "The mission cost 25 billion dollars.",
                    "transcript_span": "the mission cost 25 billion dollars.",
                    "start": 3.4,
                    "end": 5.4,
                },
            ]
        }
    )
    claims = parse_claims(raw, _transcript(), max_claims=2)
    assert len(claims) == 2
    assert "twelve astronauts" in claims[0].text.lower()
    assert claims[0].start == 0.6
    assert claims[0].end == 3.0
    assert "25 billion" in claims[1].text
    assert len(dedupe_claims(claims)) == 2


def test_parse_claims_times_span_ending_on_punctuated_word():
    raw = json.dumps(
        {"claims": [{"text": "The mission cost 25 billion dollars.",
                     "transcript_span": "the mission cost 25 billion dollars"}]}
    )
    claims = parse_claims(raw, _transcript())
    assert len(claims) == 1
    assert (claims[0].start, claims[0].end) == (3.4, 5.4)


def test_claims_with_different_figures_are_not_merged():
    first = Claim("NASA landed 12 astronauts in 1969", "s", 0.0, 1.0)
    second = Claim("NASA landed 12 astronauts in 1972", "s", 5.0, 6.0)
    kept = dedupe_claims([first, second])
    assert [claim.text for claim in kept] == [first.text, second.text]


def _text_only_transcript():
    # Text but no word timings, so the model's own times are used.
    return {"text": _transcript()["text"], "words": []}


def test_clock_style_times_are_parsed_when_no_word_span_matches():
    raw = json.dumps(
        {
            "claims": [
                {
                    "text": "Twelve astronauts landed on the Moon.",
                    "transcript_span": "landed twelve astronauts on the Moon",
                    "start": "0:05",
                    "end": "1:02:03.5",
                }
            ]
        }
    )
    claims = parse_claims(raw, _text_only_transcript())
    assert len(claims) == 1
    assert claims[0].start == 5.0
    assert claims[0].end == 3723.5


def test_unreadable_times_drop_the_claim_instead_of_crashing():
    items = [
        {"start": "soon", "end": 3.0},
        {"start": 1.0, "end": "later"},
        {"start": 1.0, "end": [3]},
        {"start": "1:2:3:4", "end": 3.0},
        {"start": "nan", "end": 3.0},
        {"start": True, "end": 3.0},
    ]
    for times in items:
        raw = json.dumps(
            {
                "claims": [
                    {
                        "text": "Twelve astronauts landed on the Moon.",
                        "transcript_span": "landed twelve astronauts on the Moon",
                        **times,
                    }
                ]
            }
        )
        assert parse_claims(raw, _text_only_transcript()) == [], times


def test_clock_style_hint_still_uses_word_timings():
    raw = json.dumps(
        {
            "claims": [
                {
                    "text": "Twelve astronauts landed on the Moon.",
                    "transcript_span": "landed twelve astronauts on the Moon",
                    "start": "0:01",
                    "end": "garbage",
                }
            ]
        }
    )
    claims = parse_claims(raw, _transcript())
    assert len(claims) == 1
    assert (claims[0].start, claims[0].end) == (1.0, 3.0)

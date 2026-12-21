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


def test_number_words_count_as_figures():
    twelve = Claim("NASA landed twelve astronauts on the Moon", "s", 0.0, 1.0)
    eleven = Claim("NASA landed eleven astronauts on the Moon", "s", 0.5, 1.5)
    kept = dedupe_claims([twelve, eleven])
    assert [claim.text for claim in kept] == [twelve.text, eleven.text]


def test_number_words_match_digits_and_compounds_are_one_figure():
    words = Claim("NASA landed a dozen astronauts on the Moon", "s", 0.0, 1.0)
    digits = Claim("NASA landed 12 astronauts on the Moon", "s", 0.5, 1.5)
    assert len(dedupe_claims([words, digits])) == 1
    # Compound number words are one figure: 25 billion is not 20 billion.
    cost = Claim("The mission cost twenty-five billion dollars", "s", 3.0, 4.0)
    other_cost = Claim("The mission cost twenty billion dollars", "s", 3.0, 4.0)
    assert len(dedupe_claims([cost, other_cost])) == 2


def test_merge_keeps_text_span_and_times_from_one_claim():
    long_text = Claim(
        "NASA landed twelve astronauts on the Moon", "twelve astronauts", 1.4, 2.4
    )
    long_span = Claim(
        "NASA landed twelve astronauts",
        "In 1969 NASA landed twelve astronauts on the Moon",
        0.0,
        3.0,
    )
    for order in ([long_text, long_span], [long_span, long_text]):
        (merged,) = dedupe_claims(order)
        assert (merged.text, merged.transcript_span, merged.start, merged.end) == (
            long_text.text,
            long_text.transcript_span,
            long_text.start,
            long_text.end,
        )


def test_merged_claim_is_checked_again_against_earlier_claims():
    short = Claim("Armstrong walked on the Moon", "a", 0.0, 1.0)
    longest = Claim("Armstrong and Aldrin walked on the Moon together in July", "c", 2.0, 3.0)
    middle = Claim("Armstrong and Aldrin walked on the Moon in July", "b", 1.0, 2.0)
    # short and longest are not near-duplicates, but middle is close to both:
    # once short absorbs middle it must be compared with longest again.
    kept = dedupe_claims([short, longest, middle])
    assert [claim.text for claim in kept] == [longest.text]
    assert dedupe_claims(kept) == kept


def test_claims_merge_up_to_fifteen_seconds_apart_without_overlap():
    first = Claim("The Moon landing took place in July 1969", "a", 0.0, 1.0)
    # The two claims do not overlap in time, so only the start gap counts.
    at_limit = Claim("The first Moon landing took place in July 1969", "b", 15.0, 16.0)
    (merged,) = dedupe_claims([first, at_limit])
    assert merged.text == at_limit.text
    past_limit = Claim("The first Moon landing took place in July 1969", "b", 15.5, 16.5)
    kept = dedupe_claims([first, past_limit])
    assert [claim.text for claim in kept] == [first.text, past_limit.text]

"""A reply cut off mid-JSON is unreadable, not the object nested inside it."""

import json
import time
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache
from vfc.claims import ClaimsParseError, first_json_object, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "Twelve astronauts landed on the Moon.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}


def test_cut_off_claim_list_is_a_parse_error_not_its_first_claim():
    transcript = json.loads(FIXTURE.read_text())
    raw = json.dumps({"claims": [CLAIM, CLAIM]})[:-30]
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)


def test_cut_off_verdict_is_not_read_or_cached(monkeypatch, tmp_path):
    full = {
        "verdict": "contradicted",
        "confidence": 0.9,
        "evidence": [{"url": "https://a.example.test/", "quote": "q"}, {"url": "u", "quote": "r"}],
        "reasoning": "x",
    }
    raw = json.dumps(full)[:-25]
    monkeypatch.setattr(pipeline, "complete", lambda *args: raw)
    cache = DiskCache(tmp_path / "cache")
    result = pipeline.judge_claim("fake", "fake-model", "claim", [], cache=cache)
    assert result["reasoning"] == "The model's verdict response could not be parsed."
    assert not list((tmp_path / "cache").rglob("*.json"))


def test_invalid_json_around_a_valid_inner_object_is_unreadable():
    with pytest.raises(ValueError):
        first_json_object('{"verdict": "supported", "evidence": [{"url": "u"},]}')


@pytest.mark.parametrize("prefix", ["", '{"a": "'])
@pytest.mark.parametrize("filler", ["{", "{x ", '{"{"', "{}{"])
def test_many_braces_do_not_take_quadratic_time(prefix, filler):
    text = prefix + filler * 40000
    started = time.perf_counter()
    try:
        first_json_object(text)
    except ValueError:
        pass
    assert time.perf_counter() - started < 1.0


def test_object_text_inside_a_cut_off_string_is_not_read():
    with pytest.raises(ValueError):
        first_json_object('{"verdict": "supported", "reasoning": "as {\\"a\\": 1} and {} sh')


@pytest.mark.parametrize(
    "prose",
    [
        'Each claim starts with {" and ends with "}. Reply: ',
        'I left a stray {" here, sorry. ',
        'Keys look like {"text"} or {"start": ...}. ',
    ],
)
def test_unmatched_brace_quote_in_prose_does_not_swallow_the_reply(prose):
    # The prose "{" read a string up to the reply's first quote and failed
    # just after it, so the next try started past the reply's own "{".
    reply = {"claims": [CLAIM]}
    assert first_json_object(prose + json.dumps(reply)) == reply
    transcript = json.loads(FIXTURE.read_text())
    assert [c.text for c in parse_claims(prose + json.dumps(reply), transcript)] == [CLAIM["text"]]

import json
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.llm as llm
import vfc.pipeline as pipeline
from vfc.claims import ClaimsParseError, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


def _fake_pipeline(monkeypatch, claim_response):
    transcript = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio: transcript)
    monkeypatch.setattr(pipeline, "complete", lambda *args: claim_response)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])


@pytest.mark.parametrize(
    "response",
    ["not json at all", '{"claims": [', "", "[1, 2]", '{"claims": 5}', '{"claims": "none"}'],
)
def test_unreadable_claim_list_is_one_line_exit_1(monkeypatch, tmp_path, capsys, response):
    _fake_pipeline(monkeypatch, response)
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    with pytest.raises(SystemExit) as info:
        cli.main(
            [str(source), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "cache")]
        )
    message = str(info.value.code)
    assert message.startswith("The model's list of claims could not be read")
    assert "\n" not in message
    assert "Traceback" not in capsys.readouterr().err
    # SystemExit with a string exits with status 1.
    assert not isinstance(info.value.code, int)


def _fake_openai(monkeypatch, body):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_post", lambda url, payload, headers: body)


@pytest.mark.parametrize(
    "body",
    [
        {"choices": [{"message": {"role": "assistant", "content": None, "refusal": "no"}}]},
        {"choices": []},
        {"error": {"message": "something"}},
        {"choices": [{"finish_reason": "stop"}]},
    ],
)
def test_openai_refusal_or_missing_choices_returns_empty_text(monkeypatch, body):
    _fake_openai(monkeypatch, body)
    assert llm.complete("openai", "m", "sys", "user") == ""


def test_openai_refusal_becomes_unverifiable_verdict(monkeypatch):
    _fake_openai(monkeypatch, {"choices": [{"message": {"content": None}}]})
    monkeypatch.setattr(pipeline, "complete", llm.complete)
    result = pipeline.judge_claim("openai", "m", "claim", [])
    assert result["verdict"] == "unverifiable"
    assert result["confidence"] == 0.0


def test_openai_refusal_on_claims_is_a_claims_parse_error(monkeypatch):
    _fake_openai(monkeypatch, {"choices": [{"message": {"content": None}}]})
    raw = llm.complete("openai", "m", "sys", "user")
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, json.loads(FIXTURE.read_text()))


def _fake_anthropic(monkeypatch, body):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_post", lambda url, payload, headers: body)


@pytest.mark.parametrize(
    "body",
    [
        {"content": [{"type": "text", "text": None}]},
        {"content": None},
        {"type": "error", "error": {"type": "overloaded_error", "message": "x"}},
        {"content": ["not a part"]},
    ],
)
def test_anthropic_null_or_missing_text_returns_empty_text(monkeypatch, body):
    _fake_anthropic(monkeypatch, body)
    assert llm.complete("anthropic", "m", "sys", "user") == ""


def test_anthropic_skips_null_text_parts_but_keeps_real_ones(monkeypatch):
    _fake_anthropic(
        monkeypatch,
        {"content": [{"type": "text", "text": None}, {"type": "text", "text": "ok"}]},
    )
    assert llm.complete("anthropic", "m", "sys", "user") == "ok"

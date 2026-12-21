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
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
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


def test_anthropic_default_model_is_current_haiku():
    assert llm.default_model("anthropic") == "claude-haiku-5-5"


def test_anthropic_request_sends_no_temperature(monkeypatch):
    sent = {}

    def fake_post(url, payload, headers):
        sent.update(payload)
        return {"content": [{"type": "text", "text": "ok"}]}

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.complete("anthropic", "claude-haiku-5-5", "sys", "user") == "ok"
    assert sent["model"] == "claude-haiku-5-5"
    assert "temperature" not in sent


def _capture_anthropic(monkeypatch, body):
    sent = {}

    def fake_post(url, payload, headers):
        sent.update(payload)
        return body

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_post", fake_post)
    return sent


def test_anthropic_reads_text_after_thinking_blocks(monkeypatch):
    _fake_anthropic(
        monkeypatch,
        {
            "stop_reason": "end_turn",
            "content": [
                {"type": "thinking", "thinking": "", "signature": "sig"},
                {"type": "redacted_thinking", "data": "x"},
                {"type": "text", "text": '[{"claim": "a"}]'},
            ],
        },
    )
    assert llm.complete("anthropic", "m", "sys", "user") == '[{"claim": "a"}]'


def test_anthropic_request_caps_effort_and_leaves_room_for_thinking(monkeypatch):
    sent = _capture_anthropic(
        monkeypatch, {"stop_reason": "end_turn", "content": [{"type": "text", "text": "ok"}]}
    )
    assert llm.complete("anthropic", "claude-haiku-5-5", "sys", "user") == "ok"
    assert sent["output_config"] == {"effort": "low"}
    assert sent["max_tokens"] >= 16000
    # budget_tokens and explicit thinking settings are not sent.
    assert "thinking" not in sent


@pytest.mark.parametrize(
    "content",
    [
        [{"type": "thinking", "thinking": "", "signature": "sig"}],
        [
            {"type": "thinking", "thinking": "", "signature": "sig"},
            {"type": "text", "text": '[{"claim": "a"}, {"cla'},
        ],
    ],
)
def test_anthropic_cut_off_reply_raises_service_error(monkeypatch, content):
    _fake_anthropic(monkeypatch, {"stop_reason": "max_tokens", "content": content})
    with pytest.raises(llm.ServiceError) as info:
        llm.complete("anthropic", "m", "sys", "user")
    assert "max_tokens" in str(info.value)
    assert "\n" not in str(info.value)


def test_openai_request_is_unchanged(monkeypatch):
    sent = {}

    def fake_post(url, payload, headers):
        sent.update(payload)
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.complete("openai", "gpt-4o-mini", "sys", "user") == "ok"
    assert "output_config" not in sent and "max_tokens" not in sent
    assert sent["temperature"] == 0
    assert "reasoning_effort" not in sent


def test_openai_default_model_is_current():
    assert llm.default_model("openai") == "gpt-6-luna"


@pytest.mark.parametrize("model", ["gpt-6-luna", "o4-mini"])
def test_openai_reasoning_model_gets_no_temperature(monkeypatch, model):
    sent = {}

    def fake_post(url, payload, headers):
        sent.update(payload)
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.complete("openai", model, "sys", "user") == "ok"
    assert sent["model"] == model
    assert "temperature" not in sent
    assert sent["reasoning_effort"] == "low"


def test_openai_fine_tuned_gpt4_model_keeps_temperature(monkeypatch):
    sent = {}

    def fake_post(url, payload, headers):
        sent.update(payload)
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_post", fake_post)
    llm.complete("openai", "ft:gpt-4.1-mini-2025-04-14:org::abc", "sys", "user")
    assert sent["temperature"] == 0
    assert "reasoning_effort" not in sent


@pytest.mark.parametrize("model", ["claude-haiku-4-5", "claude-haiku-4-5-20251001"])
def test_anthropic_model_without_effort_gets_no_output_config(monkeypatch, model):
    sent = _capture_anthropic(
        monkeypatch, {"stop_reason": "end_turn", "content": [{"type": "text", "text": "ok"}]}
    )
    assert llm.complete("anthropic", model, "sys", "user") == "ok"
    assert sent["model"] == model
    assert "output_config" not in sent and "temperature" not in sent

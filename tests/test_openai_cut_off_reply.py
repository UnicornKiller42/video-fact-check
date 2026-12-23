"""An OpenAI reply cut off at the output limit is an error, not an empty claim list."""

import json
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.llm as llm
import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIMS = [
    {
        "text": "NASA landed twelve astronauts on the Moon in 1969.",
        "transcript_span": "landed twelve astronauts on the Moon",
        "start": 1.0,
        "end": 3.0,
    },
    {
        "text": "The mission cost 25 billion dollars.",
        "transcript_span": "the mission cost 25 billion dollars",
        "start": 3.0,
        "end": 5.0,
    },
]


def _fake_openai(monkeypatch, finish_reason, content):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    body = {"choices": [{"finish_reason": finish_reason, "message": {"content": content}}]}
    monkeypatch.setattr(llm, "_post", lambda url, payload, headers: body)


def test_cut_off_bare_claim_list_ends_the_run_and_is_not_cached(monkeypatch, tmp_path, capsys):
    _fake_openai(monkeypatch, "length", json.dumps(CLAIMS)[:200])
    transcript = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    out = tmp_path / "out"
    with pytest.raises(SystemExit) as info:
        cli.main(
            [str(source), "-o", str(out), "--cache", str(tmp_path / "cache"),
             "--provider", "openai", "--search", "duckduckgo"]
        )
    message = str(info.value.code)
    assert "cut off" in message and "finish_reason length" in message
    assert "\n" not in message
    assert "No checkable claims found." not in capsys.readouterr().out
    assert not (out / "report.json").exists()
    assert not list((tmp_path / "cache").glob("llm/**/*.json"))


def test_cut_off_verdict_raises_service_error(monkeypatch):
    _fake_openai(monkeypatch, "length", '{"verdict": "contradicted", "confid')
    with pytest.raises(llm.ServiceError):
        llm.complete("openai", "m", "sys", "user")


def test_finished_reply_is_returned(monkeypatch):
    _fake_openai(monkeypatch, "stop", "ok")
    assert llm.complete("openai", "m", "sys", "user") == "ok"

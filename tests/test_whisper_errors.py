import io
import json
import urllib.error
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.errors as errors
import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod
from vfc.errors import ServiceError


def _one_chunk(monkeypatch):
    def fake_run(cmd, check, capture_output, stdin=None):
        import wave

        with wave.open(cmd[-1], "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(16000)
            out.writeframes(b"\0\0" * 160)

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)


class _Reply:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _audio(tmp_path):
    audio = tmp_path / "talk.wav"
    audio.write_bytes(b"pcm")
    return audio


@pytest.mark.parametrize(
    "failure, detail",
    [
        (
            urllib.error.HTTPError(
                "https://api.openai.com", 401, "Unauthorized", {}, io.BytesIO(b"")
            ),
            "HTTP 401 Unauthorized",
        ),
        (urllib.error.URLError("nodename nor servname provided"), "nodename"),
        (TimeoutError(), "timed out"),
    ],
)
def test_whisper_network_failure_is_one_line(monkeypatch, tmp_path, failure, detail):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-test")
    _one_chunk(monkeypatch)

    def fail(req, timeout):
        raise failure

    monkeypatch.setattr(transcribe_mod.urllib.request, "urlopen", fail)
    with pytest.raises(ServiceError) as info:
        transcribe_mod.transcribe(_audio(tmp_path))
    message = str(info.value)
    assert message.startswith("The OpenAI Whisper API request failed:")
    assert detail in message
    assert "\n" not in message
    assert "sk-secret-test" not in message


def test_whisper_reply_that_is_not_json_is_one_line(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    _one_chunk(monkeypatch)
    monkeypatch.setattr(
        transcribe_mod.urllib.request,
        "urlopen",
        lambda req, timeout: _Reply(b"<html>Bad gateway</html>"),
    )
    with pytest.raises(ServiceError, match="not valid JSON"):
        transcribe_mod.transcribe(_audio(tmp_path))


@pytest.mark.parametrize("body", [[], "text", None])
def test_whisper_reply_that_is_not_an_object_is_one_line(monkeypatch, tmp_path, body):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    _one_chunk(monkeypatch)
    monkeypatch.setattr(
        transcribe_mod.urllib.request,
        "urlopen",
        lambda req, timeout: _Reply(json.dumps(body).encode()),
    )
    with pytest.raises(ServiceError, match="Whisper API"):
        transcribe_mod.transcribe(_audio(tmp_path))


def test_whisper_words_with_unreadable_times_are_skipped(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    _one_chunk(monkeypatch)
    monkeypatch.setattr(
        transcribe_mod,
        "_whisper_request",
        lambda chunk: {
            "text": "hello there world",
            "words": [
                {"word": "hello", "start": 0.0, "end": 0.4},
                {"word": "there", "start": "soon", "end": None},
                "not a word",
                {"word": "world", "start": 1.0, "end": 1.3},
            ],
        },
    )
    result = transcribe_mod.transcribe(_audio(tmp_path))
    assert result["text"] == "hello there world"
    assert [w["word"] for w in result["words"]] == ["hello", "world"]


def test_cli_reports_whisper_failure_in_one_line_and_caches_nothing(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    _one_chunk(monkeypatch)

    def fail(req, timeout):
        raise urllib.error.HTTPError(
            "https://api.openai.com", 429, "Too Many Requests", {}, io.BytesIO(b"")
        )

    monkeypatch.setattr(transcribe_mod.urllib.request, "urlopen", fail)
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    # The 429 is asked again after 1 and 2 seconds; the test need not wait.
    waits = []
    monkeypatch.setattr(errors.time, "sleep", waits.append)
    cache = tmp_path / "cache"
    with pytest.raises(SystemExit) as info:
        cli.main([str(_audio(tmp_path)), "-o", str(tmp_path / "out"), "--cache", str(cache)])
    assert str(info.value) == (
        "The OpenAI Whisper API request failed: HTTP 429 Too Many Requests"
    )
    assert waits == [1.0, 2.0]
    # A failed transcription must not leave a transcript to reuse next run.
    assert not any(p.is_file() for p in cache.rglob("*"))

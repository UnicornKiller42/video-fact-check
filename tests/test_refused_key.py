"""A key the service refuses (HTTP 401 or 403) is named in the error."""

import io
import json
import urllib.error
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.llm as llm
import vfc.pipeline as pipeline
import vfc.search as search
import vfc.transcribe as transcribe_mod
from vfc.errors import ServiceError

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


def _refused(code, reason, body):
    def fail(*args, **kwargs):
        data = json.dumps(body).encode()
        raise urllib.error.HTTPError("https://api.example/", code, reason, {}, io.BytesIO(data))

    return fail


@pytest.mark.parametrize("provider, key", [("openai", "OPENAI_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")])
def test_model_key_refused_names_the_key(monkeypatch, provider, key):
    monkeypatch.setenv(key, "sk-wrong-secret")
    body = {"error": {"type": "authentication_error", "message": "invalid x-api-key sk-wrong-secret"}}
    monkeypatch.setattr(llm.urllib.request, "urlopen", _refused(401, "Unauthorized", body))
    with pytest.raises(ServiceError) as info:
        llm.complete(provider, "m", "sys", "user")
    message = str(info.value)
    assert "HTTP 401 Unauthorized (authentication_error)" in message
    assert f"The service did not accept {key}" in message
    assert "sk-wrong" not in message
    assert "\n" not in message


def test_whisper_403_names_openai_key(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-wrong-secret")
    monkeypatch.setattr(transcribe_mod.urllib.request, "urlopen", _refused(403, "Forbidden", {}))
    chunk = tmp_path / "chunk.wav"
    chunk.write_bytes(b"pcm")
    with pytest.raises(ServiceError) as info:
        transcribe_mod._whisper_request(chunk)
    assert str(info.value) == (
        "The OpenAI Whisper API request failed: HTTP 403 Forbidden. The service did not "
        "accept OPENAI_API_KEY; check that it holds a current key with access to this service"
    )


@pytest.mark.parametrize(
    "backend, env, key",
    [
        ("tavily", {"TAVILY_API_KEY": "t"}, "TAVILY_API_KEY"),
        ("brave", {"BRAVE_API_KEY": "b"}, "BRAVE_API_KEY"),
        ("brave", {"BRAVE_SEARCH_API_KEY": "b"}, "BRAVE_SEARCH_API_KEY"),
    ],
)
def test_search_key_refused_names_the_key_in_use(monkeypatch, backend, env, key):
    for name in ("TAVILY_API_KEY", "BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(search.urllib.request, "urlopen", _refused(401, "Unauthorized", {}))
    with pytest.raises(ServiceError) as info:
        search.search("claim", backend=backend)
    assert f"The service did not accept {key};" in str(info.value)


def test_other_errors_do_not_blame_the_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setattr(llm.urllib.request, "urlopen", _refused(400, "Bad Request", {}))
    with pytest.raises(ServiceError) as info:
        llm.complete("openai", "m", "sys", "user")
    assert str(info.value) == "The OpenAI API request failed: HTTP 400 Bad Request"


def test_cli_ends_with_status_1_and_names_the_key(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-wrong-secret")
    monkeypatch.setattr(llm.urllib.request, "urlopen", _refused(401, "Unauthorized", {}))
    transcript = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    with pytest.raises(SystemExit) as info:
        cli.main([str(source), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c")])
    message = info.value.code
    assert isinstance(message, str)  # a string exit code ends with status 1
    assert message.startswith("The OpenAI API request failed: HTTP 401 Unauthorized.")
    assert "OPENAI_API_KEY" in message
    assert "sk-wrong" not in message
    assert "Traceback" not in capsys.readouterr().err

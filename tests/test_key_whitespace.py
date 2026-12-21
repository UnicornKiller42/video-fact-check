import pytest

import vfc.llm as llm
import vfc.search as search
import vfc.transcribe as transcribe


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for key in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "TAVILY_API_KEY",
        "BRAVE_API_KEY",
        "BRAVE_SEARCH_API_KEY",
        "VFC_ALLOW_DDG",
    ):
        monkeypatch.delenv(key, raising=False)


# A key copied from a file saved on Windows keeps its "\r"; one pasted
# from a web page often keeps a space or a newline.
PADDED = ["test-key\r", " test-key ", "test-key\n", "\ttest-key\r\n"]


@pytest.mark.parametrize("value", PADDED)
def test_openai_key_is_sent_without_surrounding_whitespace(monkeypatch, value):
    monkeypatch.setenv("OPENAI_API_KEY", value)
    seen = {}

    def fake_post(url, payload, headers):
        seen.update(headers)
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.complete("openai", "m", "sys", "user") == "ok"
    assert seen["Authorization"] == "Bearer test-key"


@pytest.mark.parametrize("value", PADDED)
def test_anthropic_key_is_sent_without_surrounding_whitespace(monkeypatch, value):
    monkeypatch.setenv("ANTHROPIC_API_KEY", value)
    seen = {}

    def fake_post(url, payload, headers):
        seen.update(headers)
        return {"content": [{"type": "text", "text": "ok"}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.complete("anthropic", "m", "sys", "user") == "ok"
    assert seen["x-api-key"] == "test-key"


@pytest.mark.parametrize("value", PADDED)
def test_search_keys_are_sent_without_surrounding_whitespace(monkeypatch, value):
    monkeypatch.setenv("TAVILY_API_KEY", value)
    sent = {}
    monkeypatch.setattr(
        search, "_post_json", lambda url, payload, headers: sent.update(payload) or {"results": []}
    )
    search.search("q", backend="tavily")
    assert sent["api_key"] == "test-key"

    monkeypatch.setenv("BRAVE_API_KEY", value)
    got = {}
    monkeypatch.setattr(search, "_get", lambda url, headers=None: got.update(headers) or "{}")
    search.search("q", backend="brave")
    assert got["X-Subscription-Token"] == "test-key"


@pytest.mark.parametrize("value", ["", " ", "\r", " \r\n"])
def test_blank_keys_count_as_unset(monkeypatch, value):
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "TAVILY_API_KEY", "BRAVE_API_KEY"):
        monkeypatch.setenv(key, value)
    with pytest.raises(SystemExit) as info:
        llm.resolve_provider(None)
    assert "Set OPENAI_API_KEY or ANTHROPIC_API_KEY" in str(info.value.code)
    with pytest.raises(SystemExit) as info:
        search.resolve_search(None)
    assert str(info.value.code).startswith("No search key is set.")
    # Local transcription, not an API upload with an empty key.
    monkeypatch.setattr(transcribe, "_faster_whisper", lambda audio: "local")
    monkeypatch.setattr(transcribe, "_openai_whisper", lambda audio: "api")
    assert transcribe.transcribe("a.wav") == "local"


def test_whisper_upload_key_is_sent_without_surrounding_whitespace(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key\r")
    sent = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"text": "", "words": []}'

    def fake_urlopen(req, timeout):
        sent["auth"] = req.get_header("Authorization")
        return Reply()

    monkeypatch.setattr(transcribe.urllib.request, "urlopen", fake_urlopen)
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF")
    transcribe._whisper_request(wav)
    assert sent.get("auth") == "Bearer test-key"

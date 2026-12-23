import pytest

import vfc.llm as llm
import vfc.search as search
from vfc.keys import env_key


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


# `export OPENAI_API_KEY=$(cat key.txt)` with a key.txt saved by Notepad or
# PowerShell as UTF-8 keeps the byte order mark at the start.
MARKED = ["\ufefftest-key", "\ufefftest-key\r\n", " \ufefftest-key "]


@pytest.mark.parametrize("value", MARKED)
def test_key_loses_its_byte_order_mark(monkeypatch, value):
    monkeypatch.setenv("OPENAI_API_KEY", value)
    assert env_key("OPENAI_API_KEY") == "test-key"


@pytest.mark.parametrize("value", MARKED)
def test_openai_key_is_sent_without_byte_order_mark(monkeypatch, value):
    monkeypatch.setenv("OPENAI_API_KEY", value)
    seen = {}

    def fake_post(url, payload, headers):
        seen.update(headers)
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.complete("openai", "m", "sys", "user") == "ok"
    assert seen["Authorization"] == "Bearer test-key"


def test_search_key_is_sent_without_byte_order_mark(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "\ufefftest-key\n")
    sent = {}
    monkeypatch.setattr(
        search, "_post_json", lambda url, payload, headers: sent.update(payload) or {"results": []}
    )
    search.search("q", backend="tavily")
    assert sent["api_key"] == "test-key"


def test_byte_order_mark_alone_counts_as_unset(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "\ufeff\n")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert env_key("OPENAI_API_KEY") is None
    assert llm.resolve_provider(None) == "anthropic"

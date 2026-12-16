import pytest

from vfc.search import _duckduckgo, resolve_search


def test_refuses_duckduckgo_without_opt_in(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("VFC_ALLOW_DDG", raising=False)
    with pytest.raises(SystemExit) as caught:
        resolve_search(None)
    message = str(caught.value)
    assert "TAVILY_API_KEY" in message
    assert "BRAVE_API_KEY" in message
    assert "duckduckgo" in message


def test_duckduckgo_opt_in_by_flag_or_env(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("VFC_ALLOW_DDG", raising=False)
    assert resolve_search("duckduckgo") == "duckduckgo"
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")
    assert resolve_search(None) == "duckduckgo"


def test_api_key_preferred_over_silent_ddg(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.delenv("VFC_ALLOW_DDG", raising=False)
    assert resolve_search(None) == "tavily"


def test_pause_between_duckduckgo_requests(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("vfc.search.time.sleep", lambda seconds: sleeps.append(seconds))
    monkeypatch.setattr("vfc.search._get", lambda *args, **kwargs: "<html></html>")
    monkeypatch.setattr("vfc.search._last_ddg", 0.0)
    _duckduckgo("one", 1)
    _duckduckgo("two", 1)
    assert sleeps
    assert 1 <= sleeps[0] <= 2

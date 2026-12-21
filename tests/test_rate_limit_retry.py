import io
import json
import urllib.error
from email.message import Message

import pytest

import vfc.errors as errors_mod
import vfc.llm as llm_mod
import vfc.search as search_mod
from vfc.errors import ServiceError, retry_wait


class _Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(code, retry_after=None, body=b"{}"):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    return urllib.error.HTTPError("https://api.example/", code, "Too Many Requests", headers, io.BytesIO(data))


@pytest.fixture
def waits(monkeypatch):
    slept = []
    monkeypatch.setattr(errors_mod.time, "sleep", slept.append)
    return slept


def _fake_urlopen(monkeypatch, module, failures, reply):
    calls = []

    def fake(req, timeout=0):
        calls.append(req.full_url)
        if len(calls) <= len(failures):
            raise failures[len(calls) - 1]
        return _Reply(json.dumps(reply).encode())

    monkeypatch.setattr(module.urllib.request, "urlopen", fake)
    return calls


def test_search_waits_out_a_passing_rate_limit(monkeypatch, waits):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    reply = {"results": [{"url": "https://a.example/", "title": "A", "content": "c"}]}
    calls = _fake_urlopen(monkeypatch, search_mod, [_http_error(429, "3")], reply)
    hits = search_mod.search("claim", backend="tavily")
    assert [hit["url"] for hit in hits] == ["https://a.example/"]
    assert len(calls) == 2
    assert waits == [3.0]


def test_model_call_backs_off_without_retry_after(monkeypatch, waits):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    reply = {"choices": [{"message": {"content": "ok"}}]}
    failures = [_http_error(429), _http_error(503)]
    calls = _fake_urlopen(monkeypatch, llm_mod, failures, reply)
    assert llm_mod.complete("openai", "gpt-6-luna", "sys", "user") == "ok"
    assert len(calls) == 3
    assert waits == [1.0, 2.0]


def test_gives_up_after_two_retries(monkeypatch, waits):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    failures = [_http_error(429, "0") for _ in range(3)]
    calls = _fake_urlopen(monkeypatch, search_mod, failures, {})
    with pytest.raises(ServiceError, match="HTTP 429"):
        search_mod.search("claim", backend="tavily")
    assert len(calls) == 3


def test_no_retry_when_out_of_credit(monkeypatch, waits):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    body = {"error": {"type": "insufficient_quota", "code": "insufficient_quota"}}
    calls = _fake_urlopen(monkeypatch, llm_mod, [_http_error(429, body=body)], {})
    with pytest.raises(ServiceError) as info:
        llm_mod.complete("openai", "gpt-6-luna", "sys", "user")
    # The body was read to decide, and its code is still in the message.
    assert str(info.value).endswith("(insufficient_quota)")
    assert len(calls) == 1
    assert waits == []


@pytest.mark.parametrize(
    "code, retry_after, expected",
    [
        (429, "Wed, 21 Oct 2015 07:28:00 GMT", 0.0),  # a date in the past
        (429, "3600", None),  # too long to wait for
        (429, "60", 60.0),  # the 60 s cap itself is still waited for
        (429, "61", None),  # one second over the cap is not
        (429, "soon", 1.0),  # unreadable: back off as usual
        (500, "1", None),  # not a rate limit
        (401, None, None),
    ],
)
def test_retry_wait(code, retry_after, expected):
    assert retry_wait(_http_error(code, retry_after), 0) == expected

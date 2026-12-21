import io
import json
import urllib.error

import pytest

from vfc.errors import service_error


def _http_error(code, reason, body):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    return urllib.error.HTTPError("https://api.example/", code, reason, {}, io.BytesIO(data))


@pytest.mark.parametrize(
    "body, expected",
    [
        # OpenAI: out of credit and a passing rate limit are both 429.
        (
            {"error": {"message": "You exceeded your current quota", "type": "insufficient_quota", "code": "insufficient_quota"}},
            "HTTP 429 Too Many Requests (insufficient_quota)",
        ),
        (
            {"error": {"message": "Rate limit reached", "type": "requests", "code": "rate_limit_exceeded"}},
            "HTTP 429 Too Many Requests (rate_limit_exceeded)",
        ),
        # Anthropic names the kind in error.type.
        (
            {"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}},
            "HTTP 429 Too Many Requests (rate_limit_error)",
        ),
    ],
)
def test_http_error_names_the_kind_of_error(body, expected):
    error = service_error("OpenAI API", _http_error(429, "Too Many Requests", body))
    assert str(error) == f"The OpenAI API request failed: {expected}"


def test_key_in_error_message_is_never_shown():
    body = {
        "error": {
            "message": "Incorrect API key provided: sk-abc123*****wxyz.",
            "type": "invalid_request_error",
            "code": "invalid_api_key",
        }
    }
    text = str(service_error("OpenAI API", _http_error(401, "Unauthorized", body)))
    assert text == "The OpenAI API request failed: HTTP 401 Unauthorized (invalid_api_key)"
    assert "sk-" not in text


@pytest.mark.parametrize(
    "body",
    [b"<html>Bad gateway</html>", b"", {"detail": "nope"}, {"error": {"code": "has spaces and sk-key"}}],
)
def test_other_bodies_add_nothing(body):
    text = str(service_error("Tavily search", _http_error(502, "Bad Gateway", body)))
    assert text == "The Tavily search request failed: HTTP 502 Bad Gateway"


def test_unreadable_body_adds_nothing():
    exc = urllib.error.HTTPError("https://api.example/", 503, "Service Unavailable", {}, None)
    assert str(service_error("X", exc)) == "The X request failed: HTTP 503 Service Unavailable"


def test_anthropic_overload_names_its_kind(monkeypatch):
    import vfc.llm as llm
    from vfc.errors import ServiceError

    def overloaded(req, timeout):
        raise _http_error(529, "", {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm.urllib.request, "urlopen", overloaded)
    with pytest.raises(ServiceError) as info:
        llm.complete("anthropic", "claude-haiku-5-5", "sys", "user")
    assert str(info.value) == "The Anthropic API request failed: HTTP 529 (overloaded_error)"

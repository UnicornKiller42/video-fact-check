import json
import urllib.error
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.llm as llm
import vfc.pipeline as pipeline
import vfc.search as search_mod
from vfc.claims import parse_time
from vfc.pipeline import parse_confidence

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


# Huge integers -------------------------------------------------------------


def test_huge_integer_confidence_does_not_crash():
    assert parse_confidence(10**400) == 0.0
    assert parse_confidence(-(10**400)) == 0.0


def test_huge_integer_time_is_unreadable():
    assert parse_time(10**400) is None


# Search-result URLs --------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/page",
        "http://news.example.org/a?b=1",
        "https://8.8.8.8/",
    ],
)
def test_public_http_urls_are_fetchable(url):
    assert search_mod.is_fetchable_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/x",
        "javascript:alert(1)",
        "https://",
        "http://localhost:8080/admin",
        "http://LOCALHOST/",
        "http://api.localhost/",
        "http://127.0.0.1/",
        "http://10.1.2.3/",
        "http://192.168.1.1/",
        "http://172.16.0.5/",
        "http://169.254.169.254/latest/meta-data/",
        "http://0.0.0.0/",
        "http://[::1]/",
        "http://[fe80::1]/",
        "http://user@127.0.0.1:80/",
    ],
)
def test_local_and_non_http_urls_are_not_fetchable(url):
    assert not search_mod.is_fetchable_url(url)


def test_fetch_page_refuses_a_private_address(monkeypatch):
    monkeypatch.setattr(search_mod, "_get", lambda url, headers=None: pytest.fail("fetched"))
    with pytest.raises(ValueError):
        search_mod.fetch_page("http://127.0.0.1/")


def test_redirect_to_a_private_address_is_refused():
    handler = search_mod._PublicOnlyRedirect()
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(
            None, None, 302, "Found", {}, "http://169.254.169.254/latest/meta-data/"
        )


def _fake_run(monkeypatch, hits, fetched):
    transcript = json.loads(FIXTURE.read_text())
    words = transcript["words"]
    span = " ".join(word["word"] for word in words[:4])
    claims = {"claims": [{"text": "A claim.", "transcript_span": span, "start": 0, "end": 1}]}
    replies = iter([json.dumps(claims), json.dumps({"verdict": "unverifiable", "evidence": []})])
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", lambda *args: next(replies))
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: hits)

    def fake_fetch(url):
        fetched.append(url)
        return "page text"

    monkeypatch.setattr(pipeline, "fetch_page", fake_fetch)


def test_pipeline_skips_local_and_non_http_hits(monkeypatch, tmp_path):
    hits = [
        {"url": "file:///etc/passwd", "title": "a"},
        {"url": "http://127.0.0.1:8000/", "title": "b"},
        {"url": "https://example.com/real", "title": "c"},
    ]
    fetched = []
    _fake_run(monkeypatch, hits, fetched)
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    pipeline.run(
        str(source),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )
    assert fetched == ["https://example.com/real"]


# Network errors ------------------------------------------------------------


def _offline(*args, **kwargs):
    raise urllib.error.URLError(OSError(8, "nodename nor servname provided"))


def _unauthorized(*args, **kwargs):
    raise urllib.error.HTTPError("https://api.example/", 401, "Unauthorized", {}, None)


@pytest.mark.parametrize("failure", [_offline, _unauthorized, TimeoutError])
def test_llm_network_error_is_one_line_exit_1(monkeypatch, tmp_path, capsys, failure):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret")

    def failing_urlopen(*args, **kwargs):
        if failure is TimeoutError:
            raise TimeoutError("timed out")
        failure()

    monkeypatch.setattr(llm.urllib.request, "urlopen", failing_urlopen)
    transcript = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    with pytest.raises(SystemExit) as info:
        cli.main([str(source), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c")])
    message = info.value.code
    assert isinstance(message, str)
    assert message.startswith("The OpenAI API request failed:")
    assert "\n" not in message
    assert "sk-test-secret" not in message
    assert "Traceback" not in capsys.readouterr().err


def test_llm_reply_that_is_not_json_is_one_line(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b"<html>Bad gateway</html>"

    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: Response())
    with pytest.raises(llm.ServiceError) as info:
        llm.complete("anthropic", "m", "sys", "user")
    assert str(info.value).startswith("The Anthropic API request failed:")


@pytest.mark.parametrize("failure", [_offline, _unauthorized])
def test_search_network_error_is_one_line_exit_1(monkeypatch, tmp_path, capsys, failure):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-secret")
    monkeypatch.setattr(search_mod.urllib.request, "urlopen", lambda *a, **k: failure())
    transcript = json.loads(FIXTURE.read_text())
    words = transcript["words"]
    span = " ".join(word["word"] for word in words[:4])
    claims = {"claims": [{"text": "A claim.", "transcript_span": span, "start": 0, "end": 1}]}
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", lambda *args: json.dumps(claims))
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    with pytest.raises(SystemExit) as info:
        cli.main([str(source), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c")])
    message = info.value.code
    assert isinstance(message, str)
    assert message.startswith("The Tavily search request failed:")
    assert "\n" not in message
    assert "tvly-secret" not in message
    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize(
    "value, expected",
    [(1, 1.0), (0.5, 0.5), (85, 0.85), (100, 1.0), ("85%", 0.85), ("0.5%", 0.005)],
)
def test_confidence_scale_boundaries(value, expected):
    # 1 is full confidence, not 1%; above 1 or with a % sign it is a percentage.
    assert parse_confidence(value) == pytest.approx(expected)

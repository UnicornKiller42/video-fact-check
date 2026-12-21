"""A failed DNS lookup, certificate check or timeout says what to do."""

import json
import socket
import ssl
import urllib.error
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.llm as llm
import vfc.pipeline as pipeline
import vfc.search as search
from vfc.errors import ServiceError, service_error

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"

_DNS = socket.gaierror(8, "nodename nor servname provided, or not known")
_CERT = ssl.SSLCertVerificationError(
    1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate"
)


@pytest.mark.parametrize(
    "exc, expected",
    [
        (urllib.error.URLError(_DNS), "could not be looked up (DNS). Check the internet connection"),
        (_DNS, "could not be looked up (DNS)"),
        (urllib.error.URLError(_CERT), "TLS certificate could not be verified"),
        (urllib.error.URLError(TimeoutError("timed out")), "the request timed out. Check the internet"),
        (TimeoutError(), "the request timed out. Check the internet"),
    ],
)
def test_network_failure_says_what_went_wrong(exc, expected):
    message = str(service_error("OpenAI API", exc))
    assert message.startswith("The OpenAI API request failed: ")
    assert expected in message
    assert "Errno" not in message
    assert "\n" not in message


def test_other_url_errors_keep_their_own_words():
    exc = urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))
    assert "Connection refused" in str(service_error("X", exc))
    assert str(service_error("X", urllib.error.URLError("no host given"))) == (
        "The X request failed: no host given"
    )


def test_search_offline_is_explained(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "t")

    def offline(*args, **kwargs):
        raise urllib.error.URLError(_DNS)

    monkeypatch.setattr(search.urllib.request, "urlopen", offline)
    with pytest.raises(ServiceError, match=r"Tavily search request failed: .*\(DNS\)"):
        search.search("claim", backend="tavily")


def test_cli_offline_ends_with_status_1_and_one_line(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret")

    def offline(*args, **kwargs):
        raise urllib.error.URLError(_DNS)

    monkeypatch.setattr(llm.urllib.request, "urlopen", offline)
    transcript = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    with pytest.raises(SystemExit) as info:
        cli.main([str(source), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "c")])
    message = info.value.code
    assert isinstance(message, str)  # a string exit code ends with status 1
    assert message.startswith("The OpenAI API request failed: the service's name could not")
    assert "\n" not in message
    assert "Traceback" not in capsys.readouterr().err

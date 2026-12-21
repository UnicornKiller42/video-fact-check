"""One-line errors for failed calls to outside services."""

from __future__ import annotations

import email.utils
import http.client
import json
import math
import re
import socket
import ssl
import time
import urllib.error
from typing import Callable, TypeVar

from vfc.display import show_controls

# What a failed urllib call can raise: URLError and HTTPError are OSErrors,
# as are timeouts and dropped connections. ValueError covers a reply that
# is not JSON.
NETWORK_ERRORS = (OSError, http.client.HTTPException, ValueError)


# An error code such as "insufficient_quota" or "rate_limit_error": a plain
# word, so no part of a key or of the request can ride along with it.
_ERROR_CODE = re.compile(r"[a-z][a-z0-9_]{1,63}")


def _error_code(exc: urllib.error.HTTPError) -> str | None:
    """The code in an OpenAI or Anthropic error body, else None.

    Both send 429 for a passing rate limit and for an account with no
    credit left, which no retry will fix; only the body tells them apart.
    The message is not used, as OpenAI's quotes part of a wrong key.
    The body can be read only once, so the code is kept on the error.
    """
    if hasattr(exc, "_vfc_error_code"):
        return exc._vfc_error_code
    code = _read_error_code(exc)
    try:
        exc._vfc_error_code = code
    except AttributeError:
        pass
    return code


def _read_error_code(exc: urllib.error.HTTPError) -> str | None:
    try:
        body = json.loads(exc.read(65536).decode("utf-8"))
    except Exception:
        return None
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return None
    for value in (error.get("code"), error.get("type")):
        if isinstance(value, str) and _ERROR_CODE.fullmatch(value):
            return value
    return None


class ServiceError(RuntimeError):
    """A search, model or transcription API call failed; the message is one line."""


# A wrong, revoked or unpaid key: no rerun helps until the key is changed.
_KEY_REFUSED = {401, 403}


def service_error(service: str, exc: BaseException, key: str | None = None) -> ServiceError:
    """Describe exc without the request itself, so no key can leak.

    key is the name of the variable the request's key came from. When the
    service refuses the key (HTTP 401 or 403) the message names it, since
    the Whisper API, for one, uses OPENAI_API_KEY even with --provider
    anthropic, and "HTTP 401 Unauthorized" alone does not say which key.
    """
    if isinstance(exc, urllib.error.HTTPError):
        detail = f"HTTP {exc.code} {exc.reason}".strip()
        code = _error_code(exc)
        if code:
            detail = f"{detail} ({code})"
        if key and exc.code in _KEY_REFUSED:
            detail = (
                f"{detail}. The service did not accept {key}; "
                "check that it holds a current key with access to this service"
            )
    elif isinstance(exc, urllib.error.URLError):
        detail = _network_detail(exc.reason) or str(exc.reason)
    elif (network := _network_detail(exc)) is not None:
        detail = network
    elif isinstance(exc, ValueError):
        detail = "the reply was not valid JSON"
    else:
        detail = str(exc) or type(exc).__name__
    detail = show_controls(" ".join(detail.split())) or type(exc).__name__
    return ServiceError(f"The {service} request failed: {detail}")


def _network_detail(reason: object) -> str | None:
    """What a failed lookup, certificate check or timeout means, else None.

    urllib passes on the operating system's own words, such as "[Errno 8]
    nodename nor servname provided, or not known" for a failed DNS lookup,
    which says neither that the network is the problem nor what to do.
    """
    if isinstance(reason, socket.gaierror):
        return (
            "the service's name could not be looked up (DNS). "
            "Check the internet connection and run vfc again"
        )
    if isinstance(reason, ssl.SSLCertVerificationError):
        return (
            "the service's TLS certificate could not be verified. Check the system "
            "clock and any proxy; Python from python.org on macOS needs its "
            "Install Certificates.command run once"
        )
    if isinstance(reason, TimeoutError):
        return "the request timed out. Check the internet connection and run vfc again"
    return None


# A passing rate limit (429) or an overloaded service (503, Anthropic 529) is asked again,
# after the wait its Retry-After header names, or 1 s and then 2 s.
RETRY_STATUSES = {429, 503, 529}
MAX_RETRIES = 2
# A longer Retry-After is not waited for: the run ends with the error.
MAX_RETRY_WAIT = 60.0
# Codes no wait will fix: the account is out of credit.
_NO_RETRY_CODES = {"insufficient_quota", "billing_error", "billing_hard_limit_reached"}


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    """Seconds named by Retry-After (a number or an HTTP date), else None."""
    value = exc.headers.get("Retry-After") if exc.headers is not None else None
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError, IndexError):
            return None
        if when is None or when.tzinfo is None:
            return None
        seconds = when.timestamp() - time.time()
    if not math.isfinite(seconds):
        return None
    return max(0.0, seconds)


def retry_wait(exc: BaseException, attempt: int) -> float | None:
    """Seconds to wait before asking again after exc, or None to give up."""
    if not isinstance(exc, urllib.error.HTTPError) or exc.code not in RETRY_STATUSES:
        return None
    if attempt >= MAX_RETRIES or _error_code(exc) in _NO_RETRY_CODES:
        return None
    wait = _retry_after(exc)
    if wait is None:
        wait = float(2**attempt)
    return wait if wait <= MAX_RETRY_WAIT else None


_T = TypeVar("_T")


def with_retries(call: Callable[[], _T], sleep: Callable[[float], None] | None = None) -> _T:
    """call(), asked again after a passing rate limit or overload.

    Brave's free plan allows one search a second, and OpenAI and Anthropic
    send 429 for short bursts. Without a retry one such reply ended the whole
    run, after the transcription and claim calls were paid for.
    """
    attempt = 0
    while True:
        try:
            return call()
        except urllib.error.HTTPError as exc:
            wait = retry_wait(exc, attempt)
            if wait is None:
                raise
        (sleep or time.sleep)(wait)
        attempt += 1

"""One-line errors for failed calls to outside services."""

from __future__ import annotations

import http.client
import urllib.error

from vfc.display import show_controls

# What a failed urllib call can raise: URLError and HTTPError are OSErrors,
# as are timeouts and dropped connections. ValueError covers a reply that
# is not JSON.
NETWORK_ERRORS = (OSError, http.client.HTTPException, ValueError)


class ServiceError(RuntimeError):
    """A search, model or transcription API call failed; the message is one line."""


def service_error(service: str, exc: BaseException) -> ServiceError:
    """Describe exc without the request itself, so no key can leak."""
    if isinstance(exc, urllib.error.HTTPError):
        detail = f"HTTP {exc.code} {exc.reason}".strip()
    elif isinstance(exc, urllib.error.URLError):
        detail = str(exc.reason)
    elif isinstance(exc, TimeoutError):
        detail = "the request timed out"
    elif isinstance(exc, ValueError):
        detail = "the reply was not valid JSON"
    else:
        detail = str(exc) or type(exc).__name__
    detail = show_controls(" ".join(detail.split())) or type(exc).__name__
    return ServiceError(f"The {service} request failed: {detail}")

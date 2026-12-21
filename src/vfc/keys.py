"""API keys from the environment."""

from __future__ import annotations

import os


def env_key(name: str) -> str | None:
    """The key in environment variable name, without surrounding whitespace.

    A key read from a file saved on Windows keeps its "\\r", and one pasted
    from a web page often keeps a space or newline. Sent as is, the "\\r"
    makes the HTTP request fail before it is sent. A blank key counts as unset.
    """
    return (os.environ.get(name) or "").strip() or None

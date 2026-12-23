"""API keys from the environment."""

from __future__ import annotations

import os


def env_key(name: str) -> str | None:
    """The key in environment variable name, without surrounding whitespace.

    A key read from a file saved on Windows keeps its "\\r", and one pasted
    from a web page often keeps a space or newline. Sent as is, the "\\r"
    makes the HTTP request fail before it is sent. A file saved by Notepad
    or PowerShell as UTF-8 also starts with a byte order mark, which made
    the request fail with "the reply was not valid JSON". A blank key
    counts as unset.
    """
    return (os.environ.get(name) or "").strip().lstrip("\ufeff").strip() or None

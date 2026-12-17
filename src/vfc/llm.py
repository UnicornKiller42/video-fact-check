"""Chat completions for OpenAI and Anthropic."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

from vfc.errors import NETWORK_ERRORS, ServiceError, service_error

__all__ = ["ServiceError", "complete", "default_model", "resolve_provider"]

_SERVICE_NAMES = {"openai": "OpenAI API", "anthropic": "Anthropic API"}


def resolve_provider(explicit: str | None) -> str:
    if explicit:
        name = explicit.lower()
        if name not in {"openai", "anthropic"}:
            raise SystemExit("provider must be openai or anthropic")
        return name
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    raise SystemExit(
        "Set OPENAI_API_KEY or ANTHROPIC_API_KEY to extract and judge claims."
    )


def default_model(provider: str) -> str:
    if provider == "anthropic":
        return "claude-3-5-haiku-latest"
    return "gpt-4o-mini"


def complete(provider: str, model: str, system: str, user: str) -> str:
    if provider == "openai":
        call = _openai
    elif provider == "anthropic":
        call = _anthropic
    else:
        raise SystemExit(f"unknown provider {provider}")
    try:
        return call(model, system, user)
    except NETWORK_ERRORS as exc:
        raise service_error(_SERVICE_NAMES[provider], exc) from exc


def _post(url: str, payload: dict, headers: dict[str, str]) -> dict[str, Any]:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def _openai(model: str, system: str, user: str) -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    body = _post(
        "https://api.openai.com/v1/chat/completions",
        {
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
        {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    # A refusal has null content; a malformed body may lack choices. Either way
    # return "" so the claim and verdict parsers report it instead of crashing.
    choices = body.get("choices") if isinstance(body, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return content if isinstance(content, str) else ""


def _anthropic(model: str, system: str, user: str) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY is not set")
    body = _post(
        "https://api.anthropic.com/v1/messages",
        {
            "model": model,
            "max_tokens": 4096,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
        {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
    )
    # A text part may carry null text, and an error body has no content list.
    # Return "" (or the readable parts) so the parsers report it, as _openai does.
    parts = body.get("content") if isinstance(body, dict) else None
    if not isinstance(parts, list):
        return ""
    texts = [
        part["text"]
        for part in parts
        if isinstance(part, dict)
        and part.get("type") == "text"
        and isinstance(part.get("text"), str)
    ]
    return "\n".join(texts)

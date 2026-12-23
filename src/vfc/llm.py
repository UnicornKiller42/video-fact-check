"""Chat completions for OpenAI and Anthropic."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from vfc.errors import NETWORK_ERRORS, ServiceError, service_error, with_retries
from vfc.keys import env_key

__all__ = ["CutOffError", "ServiceError", "complete", "default_model", "resolve_provider"]

_SERVICE_NAMES = {"openai": "OpenAI API", "anthropic": "Anthropic API"}


class CutOffError(ServiceError):
    """The reply was cut off at the model's output limit. A cut-off claim
    list ends the run; a cut-off verdict leaves only its claim unverifiable."""

# Under the ~16K cap advised for non-streaming requests; thinking shares it.
_ANTHROPIC_MAX_TOKENS = 16000

# Claude Haiku 4.5 is still served but rejects output_config effort with a 400.
_ANTHROPIC_NO_EFFORT = ("claude-haiku-4-5",)


_KEY_NAMES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def provider_name(explicit: str) -> str:
    name = explicit.lower()
    if name not in _KEY_NAMES:
        raise SystemExit("provider must be openai or anthropic")
    return name


def missing_key(provider: str) -> str | None:
    """The name of the provider's key when it is not set, else None."""
    key = _KEY_NAMES.get(provider)
    return key if key and not env_key(key) else None


def resolve_provider(explicit: str | None) -> str:
    if explicit:
        name = provider_name(explicit)
        # Checked here, before the download and transcription, rather than
        # at the first model call after them.
        missing = missing_key(name)
        if missing:
            raise SystemExit(f"--provider {name} needs {missing}, which is not set.")
        return name
    if env_key("OPENAI_API_KEY"):
        return "openai"
    if env_key("ANTHROPIC_API_KEY"):
        return "anthropic"
    raise SystemExit(
        "Set OPENAI_API_KEY or ANTHROPIC_API_KEY to extract and judge claims."
    )


def default_model(provider: str) -> str:
    if provider == "anthropic":
        return "claude-haiku-5-5"
    # gpt-4o-mini shuts down on 14 January 2027; OpenAI names gpt-6-luna as
    # its replacement.
    return "gpt-6-luna"


def _openai_sampling(model: str) -> dict[str, Any]:
    """Temperature 0 for GPT-4-era chat models, low reasoning effort otherwise.

    gpt-6-luna and other reasoning models think by default (effort medium) and
    refuse temperature unless reasoning is turned off, so they get no temperature.
    Low effort keeps the simple extraction and verdict calls cheap and quick.
    """
    base = model[3:] if model.startswith("ft:") else model
    if base.startswith(("gpt-4", "gpt-3.5")):
        return {"temperature": 0}
    return {"reasoning_effort": "low"}


def complete(provider: str, model: str, system: str, user: str) -> str:
    if provider == "openai":
        call = _openai
    elif provider == "anthropic":
        call = _anthropic
    else:
        raise SystemExit(f"unknown provider {provider}")
    try:
        return with_retries(lambda: call(model, system, user))
    except NETWORK_ERRORS as exc:
        raise service_error(_SERVICE_NAMES[provider], exc, _KEY_NAMES[provider]) from exc


def _post(url: str, payload: dict, headers: dict[str, str]) -> dict[str, Any]:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def _openai(model: str, system: str, user: str) -> str:
    key = env_key("OPENAI_API_KEY")
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")
    body = _post(
        "https://api.openai.com/v1/chat/completions",
        {
            "model": model,
            **_openai_sampling(model),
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
    if choices[0].get("finish_reason") == "length":
        # Cut off, as with Anthropic's max_tokens: half a bare claim list read
        # as no claims at all, and the run ended with "No checkable claims found."
        raise CutOffError(
            "The OpenAI API reply was cut off at the model's output limit "
            "(finish_reason length), so it was not used. Try a shorter video."
        )
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return content if isinstance(content, str) else ""


def _anthropic(model: str, system: str, user: str) -> str:
    key = env_key("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY is not set")
    body = _post(
        "https://api.anthropic.com/v1/messages",
        {
            "model": model,
            # Claude Haiku 5.5 thinks by default and thinking counts toward
            # max_tokens, so leave room for it plus a long claim list.
            "max_tokens": _ANTHROPIC_MAX_TOKENS,
            # Extraction and verdicts are simple tasks: low effort means less
            # (often no) thinking, which is cheaper and leaves room for the answer.
            **(
                {}
                if model.startswith(_ANTHROPIC_NO_EFFORT)
                else {"output_config": {"effort": "low"}}
            ),
            # No temperature: Claude Haiku 5.5 rejects a non-default value with a 400.
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
        {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
    )
    if isinstance(body, dict) and body.get("stop_reason") == "max_tokens":
        # The reply was cut off; parsing half a JSON list would drop claims silently.
        raise CutOffError(
            f"The Anthropic API reply was cut off at {_ANTHROPIC_MAX_TOKENS} tokens "
            "(stop_reason max_tokens), so it was not used. Try a shorter video."
        )
    # Only text parts are the answer: thinking (or other) parts come first on
    # models that think, so never read content[0] as the reply.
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

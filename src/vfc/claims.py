"""Parse atomic factual claims from a model response."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

from vfc.quotes import fold_whitespace
from vfc.timestamps import span_bounds


@dataclass
class Claim:
    text: str
    transcript_span: str
    start: float
    end: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "transcript_span": self.transcript_span,
            "start": self.start,
            "end": self.end,
        }


class ClaimsParseError(ValueError):
    """The model's claim list was not readable JSON."""


def _extract_json(raw: str) -> dict:
    text = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ClaimsParseError("claim response is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ClaimsParseError("claim response must be a JSON object")
    return data


def parse_time(value: Any) -> float | None:
    """Seconds from a number, "12.5", "0:05", or "1:02:03.5"; None if unreadable."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        parts = text.split(":")
        if len(parts) > 3:
            return None
        try:
            numbers = [float(part) for part in parts]
        except ValueError:
            return None
        if len(numbers) > 1 and any(number < 0 for number in numbers):
            return None
        seconds = 0.0
        for number in numbers:
            seconds = seconds * 60 + number
    else:
        return None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return seconds


def transcript_text(transcript: dict) -> str:
    if transcript.get("text"):
        return str(transcript["text"])
    return " ".join(str(word.get("word", "")) for word in transcript.get("words") or [])


def parse_claims(
    raw: str, transcript: dict, max_claims: int | None = None
) -> list[Claim]:
    data = _extract_json(raw)
    items = data.get("claims") or []
    if not isinstance(items, list):
        raise ClaimsParseError("claims must be a JSON list")
    full = fold_whitespace(transcript_text(transcript))
    words = list(transcript.get("words") or [])
    claims: list[Claim] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "").strip().lower()
        if kind == "opinion":
            continue
        span = str(item.get("transcript_span") or "").strip()
        text = str(item.get("text") or "").strip()
        if not span or not text:
            continue
        if fold_whitespace(span) not in full:
            continue
        start = parse_time(item.get("start"))
        end = parse_time(item.get("end"))
        bounds = span_bounds(words, span, near=start)
        if bounds is not None:
            start, end = bounds
        if start is None or end is None:
            continue
        claims.append(
            Claim(
                text=text,
                transcript_span=span,
                start=start,
                end=end,
            )
        )
    return dedupe_claims(claims)[: max_claims if max_claims is not None else None]


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    stop = {"the", "a", "an", "of", "to", "and", "in", "on", "for", "was", "were"}
    kept = {word for word in words if word not in stop}
    return kept or set(words)


def _near_duplicate(left: Claim, right: Claim) -> bool:
    left_tokens = _tokens(left.text)
    right_tokens = _tokens(right.text)
    if not left_tokens or not right_tokens:
        return False
    # Different figures ("in 1969" vs "in 1972") are different claims.
    left_numbers = {token for token in left_tokens if any(c.isdigit() for c in token)}
    right_numbers = {token for token in right_tokens if any(c.isdigit() for c in token)}
    if left_numbers and right_numbers and left_numbers != right_numbers:
        return False
    overlap = len(left_tokens & right_tokens)
    union = len(left_tokens | right_tokens)
    jaccard = overlap / union
    smaller, larger = (
        (left_tokens, right_tokens)
        if len(left_tokens) <= len(right_tokens)
        else (right_tokens, left_tokens)
    )
    contained = smaller <= larger and len(smaller) / len(larger) >= 0.75
    close_in_time = min(left.end, right.end) >= max(left.start, right.start) or abs(
        left.start - right.start
    ) <= 15
    if not close_in_time:
        return False
    return jaccard >= 0.6 or contained


def _merge(left: Claim, right: Claim) -> Claim:
    text = left.text if len(left.text) >= len(right.text) else right.text
    span = (
        left.transcript_span
        if len(left.transcript_span) >= len(right.transcript_span)
        else right.transcript_span
    )
    return Claim(
        text=text,
        transcript_span=span,
        start=min(left.start, right.start),
        end=max(left.end, right.end),
    )


def dedupe_claims(claims: list[Claim]) -> list[Claim]:
    kept: list[Claim] = []
    for claim in claims:
        for index, previous in enumerate(kept):
            if _near_duplicate(previous, claim):
                kept[index] = _merge(previous, claim)
                break
        else:
            kept.append(claim)
    return kept

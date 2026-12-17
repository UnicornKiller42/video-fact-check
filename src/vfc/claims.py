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
        try:
            seconds = float(value)
        except OverflowError:  # an int too large for a float
            return None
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


_UNITS = {
    word: value
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve "
        "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}
_TENS = {
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_SCALES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
_NUMBER_TOKEN = re.compile(r"^\d+(?:[.,]\d+)*$")


def _is_number_word(word: str) -> bool:
    return (
        word in _UNITS
        or word in _TENS
        or word in _SCALES
        or word in {"hundred", "dozen"}
    )


def _format_figure(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _figures(text: str) -> set[str]:
    """Figures in a claim, with number words written as digits.

    "twelve", "a dozen" and "12" all give "12"; "25 billion" and
    "twenty-five billion" both give "25000000000". Tokens that mix letters
    and digits ("covid19") are kept as they are.
    """
    tokens = re.findall(r"[a-z0-9]+(?:[.,]\d+)*", text.lower())
    figures: set[str] = set()
    total = 0.0
    current = 0.0
    active = False
    previous = ""

    def flush() -> None:
        nonlocal total, current, active
        if active:
            figures.add(_format_figure(total + current))
        total = current = 0.0
        active = False

    for index, token in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else ""
        if _NUMBER_TOKEN.match(token):
            flush()
            try:
                current = float(token.replace(",", ""))  # "1,000" -> 1000
            except ValueError:  # "1.2.3"
                figures.add(token)
            else:
                active = True
        elif any(char.isdigit() for char in token):
            flush()
            figures.add(token)
        elif token in _UNITS or token in _TENS:
            value = _UNITS.get(token, _TENS.get(token, 0))
            # "twenty five" and "hundred and five" continue one figure;
            # "twelve eleven" or "25 twelve" are two.
            continues = (previous in {"twenty", *_TENS} and token in _UNITS and 0 < value < 10) or (
                previous in {"hundred", "and", *_SCALES}
            )
            if active and not continues:
                flush()
            current += value
            active = True
        elif token == "hundred":
            current = (current or 1) * 100
            active = True
        elif token == "dozen":
            current = (current or 1) * 12
            active = True
        elif token in _SCALES:
            total += (current or 1) * _SCALES[token]
            current = 0.0
            active = True
        elif token == "a" and not active and following in {"hundred", "dozen", *_SCALES}:
            active = True  # "a dozen", "a million": the multiplier is one
        elif token == "and" and active and previous in {"hundred", *_SCALES} and _is_number_word(following):
            pass  # "one hundred and five"
        else:
            flush()
        previous = token
    flush()
    return figures


def _near_duplicate(left: Claim, right: Claim) -> bool:
    left_tokens = _tokens(left.text)
    right_tokens = _tokens(right.text)
    if not left_tokens or not right_tokens:
        return False
    # Different figures ("in 1969" vs "in 1972", "twelve" vs "eleven") are
    # different claims. Number words count as figures here only.
    left_numbers = _figures(left.text)
    right_numbers = _figures(right.text)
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
    """Keep the fuller claim whole: its text, span and the times of that span.

    Mixing one claim's text with the other's span (or times) would quote the
    video for words it does not contain. Ties keep the earlier claim.
    """
    chosen = right if len(right.text) > len(left.text) else left
    return Claim(
        text=chosen.text,
        transcript_span=chosen.transcript_span,
        start=chosen.start,
        end=chosen.end,
    )


def dedupe_claims(claims: list[Claim]) -> list[Claim]:
    """Merge near-duplicates; a merged claim is checked again against the rest.

    The merged claim takes the place of the earliest claim it absorbed, so the
    result does not depend on which pair happened to be compared first.
    """
    kept: list[Claim] = []
    for claim in claims:
        current = claim
        position = len(kept)
        merged = True
        while merged:
            merged = False
            for index, previous in enumerate(kept):
                if _near_duplicate(previous, current):
                    current = _merge(previous, current)
                    del kept[index]
                    position = min(position, index)
                    merged = True
                    break
        kept.insert(min(position, len(kept)), current)
    return kept

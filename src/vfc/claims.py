"""Parse atomic factual claims from a model response."""

from __future__ import annotations

import json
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


def _extract_json(raw: str) -> dict:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("claim response must be a JSON object")
    return data


def transcript_text(transcript: dict) -> str:
    if transcript.get("text"):
        return str(transcript["text"])
    return " ".join(str(word.get("word", "")) for word in transcript.get("words") or [])


def parse_claims(
    raw: str, transcript: dict, max_claims: int | None = None
) -> list[Claim]:
    data = _extract_json(raw)
    items = data.get("claims") or []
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
        bounds = span_bounds(words, span)
        start = item.get("start")
        end = item.get("end")
        if bounds is not None:
            start, end = bounds
        if start is None or end is None:
            continue
        claims.append(
            Claim(
                text=text,
                transcript_span=span,
                start=float(start),
                end=float(end),
            )
        )
        if max_claims is not None and len(claims) >= max_claims:
            break
    return claims

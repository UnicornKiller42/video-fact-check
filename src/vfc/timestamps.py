"""Timestamp formatting and YouTube deep links."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urlparse


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def youtube_video_id(url: str) -> str | None:
    if not url or "://" not in url:
        return None
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")
    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
        return video_id or None
    if host in {"youtube.com", "m.youtube.com", "music.youtube.com"}:
        if parsed.path == "/watch":
            ids = parse_qs(parsed.query).get("v", [])
            return ids[0] if ids else None
        match = re.match(r"^/(embed|shorts|live)/([^/?#]+)", parsed.path)
        if match:
            return match.group(2)
    return None


def youtube_deep_link(url: str, start_seconds: float) -> str | None:
    video_id = youtube_video_id(url)
    if not video_id:
        return None
    t = max(0, int(start_seconds))
    return f"https://www.youtube.com/watch?v={video_id}&t={t}s"


def _tokens(text: str) -> list[str]:
    return text.split()


def span_bounds(words: list[dict[str, Any]], span: str) -> tuple[float, float] | None:
    """Return start/end of the first word sequence that equals span."""
    target = _tokens(span.strip())
    if not target:
        return None
    tokens = [str(word.get("word", "")) for word in words]
    n = len(target)
    for i in range(0, len(tokens) - n + 1):
        if tokens[i : i + n] == target:
            return float(words[i]["start"]), float(words[i + n - 1]["end"])
    return None

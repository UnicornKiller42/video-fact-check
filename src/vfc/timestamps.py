"""Timestamp formatting and YouTube deep links."""

from __future__ import annotations

import re
import string
import unicodedata
from typing import Any
from urllib.parse import parse_qs, urlparse

from vfc.quotes import _CHAR_MAP

# YouTube IDs use only letters, digits, "-" and "_". Anything else is not an
# ID, and would break out of the deep link written into the reports.
# fullmatch, not "$": "$" also matches before a final newline, so
# "watch?v=abc%0A" would give the ID "abc\n".
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]+")


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def is_youtube_video_id(value: Any) -> bool:
    """True only for a non-empty string of letters, digits, "-" and "_"."""
    return isinstance(value, str) and _VIDEO_ID.fullmatch(value) is not None


def youtube_video_id(url: str) -> str | None:
    video_id = _raw_video_id(url)
    if video_id and is_youtube_video_id(video_id):
        return video_id
    return None


_YOUTUBE_HOSTS = {"youtube.com", "m.youtube.com", "music.youtube.com"}
_NOCOOKIE_HOSTS = {"youtube-nocookie.com"}
# Embed paths that name a playlist or a channel's live stream, not a video.
# Both are 11 characters of the ID alphabet, so the ID check lets them pass.
_NOT_VIDEO_IDS = {"videoseries", "live_stream"}


def _raw_video_id(url: str) -> str | None:
    if not url or "://" not in url:
        return None
    try:
        parsed = urlparse(url)
        # hostname drops a port and user info and lowercases the host;
        # netloc would keep "youtube.com:443" and so miss the ID.
        host = (parsed.hostname or "").rstrip(".").removeprefix("www.")
    except ValueError:
        return None
    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
        return video_id or None
    if host in _YOUTUBE_HOSTS or host in _NOCOOKIE_HOSTS:
        if parsed.path == "/watch" and host in _YOUTUBE_HOSTS:
            ids = parse_qs(parsed.query).get("v", [])
            return ids[0] if ids else None
        pattern = r"^/(embed)/([^/?#]+)" if host in _NOCOOKIE_HOSTS else (
            r"^/(embed|shorts|live)/([^/?#]+)"
        )
        match = re.match(pattern, parsed.path)
        if match and match.group(2) not in _NOT_VIDEO_IDS:
            return match.group(2)
    return None


def youtube_deep_link(url: str, start_seconds: float) -> str | None:
    video_id = youtube_video_id(url)
    if not video_id:
        return None
    t = max(0, int(start_seconds))
    return f"https://www.youtube.com/watch?v={video_id}&t={t}s"


_FIGURE = re.compile(r"[-+$£€¥]?\d[\d.,]*\d%?|[-+$£€¥]?\d%?")
# A comma between groups of three digits only separates thousands:
# "1,000" is "1000". "1,5" is left alone.
_GROUPED = re.compile(r"[-+$£€¥]?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?")


def _norm(token: str) -> str:
    """Compare words without case or surrounding punctuation ("Moon." == "moon").

    Curly and straight apostrophes count as the same ("didn’t" == "didn't").
    """
    token = unicodedata.normalize("NFKC", token).translate(_CHAR_MAP)
    # A sign, currency symbol or percent sign changes a figure: "-5" is not
    # "5" and "5%" is not "5".
    figure = _FIGURE.fullmatch(token.strip("“”‘’«»…–—\"'()[]{}<>.,;:!?"))
    if figure:
        value = figure.group(0)
        if _GROUPED.fullmatch(value):
            value = value.replace(",", "")
        return value.casefold()
    stripped = token.strip(string.punctuation + "“”‘’«»…–—")
    return (stripped or token).casefold()


# A hyphen inside a word ("well-known", "1990-1995"). Whisper times such a
# word as two, "well" and "known" (or "well-" and "known"), so words are
# compared in parts. A sign in front of a figure ("-5") is not split off.
_INNER_HYPHEN = re.compile(r"(?<=\w)-(?=\w)")


# A lone "-", "−" or "–" right before a number is its sign: "is - 40" is
# not "is 40". A number may follow an opening quote or a currency symbol.
_SIGN = frozenset("-\u2212\u2013")
_NUMBER = re.compile(r"[\"'“‘«(\[]*[$£€¥]?\d")


def _parts(token: str, next_token: str = "") -> list[str]:
    # A lone "—", "-" or "..." is in Whisper's text but not in its timed
    # words, and an empty timed word is not in the text: neither is a word.
    # A sign before a number is kept, or a quote could drop it and still
    # be found in the text.
    if not any(ch.isalnum() for ch in token):
        if token in _SIGN and _NUMBER.match(unicodedata.normalize("NFKC", next_token)):
            return ["-"]
        return []
    return _INNER_HYPHEN.split(_norm(token))


def _token_parts(tokens: list[str]) -> list[list[str]]:
    """_parts of each token, given the token after it."""
    return [
        _parts(token, tokens[i + 1] if i + 1 < len(tokens) else "")
        for i, token in enumerate(tokens)
    ]


def _tokens(text: str) -> list[str]:
    return [part for parts in _token_parts(text.split()) for part in parts]


def span_in_text(span: str, text: str) -> bool:
    """True when the span's words occur in a row in the text.

    Case, punctuation around words and curly quotes are ignored, the same
    way span_bounds compares words, so "nasa landed" matches "NASA landed,".
    """
    target = _tokens(span)
    if not target:
        return False
    tokens = _tokens(text)
    n = len(target)
    return any(tokens[i : i + n] == target for i in range(len(tokens) - n + 1))


def span_bounds(
    words: list[dict[str, Any]], span: str, near: float | None = None
) -> tuple[float, float] | None:
    """Return start/end of the word sequence that equals span.

    When the span occurs more than once, pick the occurrence whose start is
    closest to ``near`` (if given), else the first one.
    """
    target = _tokens(span.strip())
    if not target:
        return None
    tokens: list[str] = []
    owner: list[int] = []
    texts = [str(word.get("word", "")).strip() for word in words]
    for index, parts in enumerate(_token_parts(texts)):
        tokens.extend(parts)
        owner.extend([index] * len(parts))
    n = len(target)
    best: tuple[float, float] | None = None
    for i in range(0, len(tokens) - n + 1):
        if tokens[i : i + n] == target:
            first, last = words[owner[i]], words[owner[i + n - 1]]
            bounds = float(first["start"]), float(last["end"])
            if near is None:
                return bounds
            if best is None or abs(bounds[0] - near) < abs(best[0] - near):
                best = bounds
    if best is None and any(_unspaced(ch) for ch in span):
        return _unspaced_bounds(words, span, near)
    return best


# Scripts written without spaces between words. Whisper splits them into
# words of its own choosing ("阿波罗", "11", "号"), so a quoted span is one
# "word" that never equals a run of them.
_UNSPACED_NAMES = ("THAI ", "LAO ", "KHMER ", "MYANMAR ")


def _unspaced(char: str) -> bool:
    if unicodedata.east_asian_width(char) in ("W", "F"):
        return not unicodedata.name(char, "").startswith("HANGUL")
    return unicodedata.name(char, "").startswith(_UNSPACED_NAMES)


def _letters(pieces: list[str]) -> tuple[str, list[int]]:
    """The pieces joined without spaces or punctuation, compared like _norm.

    Also returns, for each letter kept, the index of the piece it came from.
    A decimal point between digits and a percent sign are kept: "3.5亿" is
    not "35亿" and "5%" is not "5". They are judged on the joined text, since
    Whisper may give "3", "." and "5" as three words.
    """
    text = ""
    owner: list[int] = []
    for index, piece in enumerate(pieces):
        piece = unicodedata.normalize("NFKC", piece).translate(_CHAR_MAP).casefold()
        text += piece
        owner.extend([index] * len(piece))
    kept = []
    kept_owner: list[int] = []
    for at, ch in enumerate(text):
        if ch.isspace():
            continue
        if unicodedata.category(ch).startswith("P") and not (
            ch == "%"
            or (ch == "." and 0 < at < len(text) - 1
                and text[at - 1].isdigit() and text[at + 1].isdigit())
        ):
            continue
        kept.append(ch)
        kept_owner.append(owner[at])
    return "".join(kept), kept_owner


def _unspaced_bounds(
    words: list[dict[str, Any]], span: str, near: float | None
) -> tuple[float, float] | None:
    """span_bounds for Chinese, Japanese or Thai: match letter by letter."""
    target, _ = _letters([span])
    if not target:
        return None
    joined, owner = _letters([str(word.get("word", "")) for word in words])
    best: tuple[float, float] | None = None
    at = joined.find(target)
    while at != -1:
        first, last = words[owner[at]], words[owner[at + len(target) - 1]]
        bounds = float(first["start"]), float(last["end"])
        if near is None:
            return bounds
        if best is None or abs(bounds[0] - near) < abs(best[0] - near):
            best = bounds
        at = joined.find(target, at + 1)
    return best

"""Timestamp formatting and YouTube deep links."""

from __future__ import annotations

import functools
import re
import string
import unicodedata
from typing import Any, Iterator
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


def _split_hyphens(word: str) -> list[str]:
    """The word split at inner hyphens, except a minus sign that follows a
    Chinese or Japanese letter: "气温-40度" is one word, or "40度" would be
    found in it, but "1990-1995" is two."""
    parts, start = [], 0
    for match in _INNER_HYPHEN.finditer(word):
        at = match.start()
        if _unspaced(word[at - 1]) and word[at + 1].isdigit():
            continue
        parts.append(word[start:at])
        start = at + 1
    parts.append(word[start:])
    return parts


# A lone "-", "−" or "–" right before a number is its sign: "is - 40" is
# not "is 40". A number may follow an opening quote or a currency symbol.
_SIGN = frozenset("-\u2212\u2013")
_NUMBER = re.compile(r"[\"'“‘«(\[]*[$£€¥]?\d")


def _parts(token: str, next_token: str = "") -> list[tuple[str, str, str]]:
    """The word's parts, each with the figure marks _norm took off its edges.

    _norm drops a sign before a word and a percent sign after it, which
    claim merging wants, but a quote must keep them: "40度" is not "-40度"
    and "增长5" is not "增长5%". So each part carries the mark that stood
    right before its first digit or right after its last one.
    """
    # A lone "—", "-" or "..." is in Whisper's text but not in its timed
    # words, and an empty timed word is not in the text: neither is a word.
    # A sign before a number is kept, or a quote could drop it and still
    # be found in the text.
    if not any(ch.isalnum() for ch in token):
        if token in _SIGN and _NUMBER.match(unicodedata.normalize("NFKC", next_token)):
            return [("-", "", "")]
        return []
    parts = [(part, "", "") for part in _split_hyphens(_norm(token))]
    before, after = _edge_marks(token)
    parts[0] = (parts[0][0], before, parts[0][2])
    parts[-1] = (parts[-1][0], parts[-1][1], after)
    return parts


_EDGE_PUNCTUATION = string.punctuation + "“”‘’«»…–—"


def _edge_marks(token: str) -> tuple[str, str]:
    """The sign or currency mark right before the word's first digit and the
    percent or per-mille sign right after its last one, when the word's
    surrounding punctuation holds them ("-40度" gives "-", "5%)" gives "%")."""
    token = unicodedata.normalize("NFKC", token).translate(_CHAR_MAP).casefold()
    body = token.strip(_EDGE_PUNCTUATION)
    if not body:
        return "", ""
    start = token.find(body)
    lead, trail = token[:start], token[start + len(body) :]
    before = lead[-1:] if body[0].isdigit() and lead[-1:] in _FIGURE_BEFORE else ""
    after = trail[:1] if body[-1].isdigit() and trail[:1] in _FIGURE_AFTER else ""
    return before, after


def _token_parts(tokens: list[str]) -> list[list[tuple[str, str, str]]]:
    """_parts of each token, given the token after it."""
    return [
        _parts(token, tokens[i + 1] if i + 1 < len(tokens) else "")
        for i, token in enumerate(tokens)
    ]


def _tokens(text: str) -> list[tuple[str, str, str]]:
    return [part for parts in _token_parts(text.split()) for part in parts]


def span_in_text(span: str, text: str) -> bool:
    """True when the span's words occur in a row in the text.

    Case, punctuation around words and curly quotes are ignored, the same
    way span_bounds compares words, so "nasa landed" matches "NASA landed,".
    A span in Chinese, Japanese or Thai is also compared letter by letter, as
    span_bounds times it: "阿波罗 11 号" or "１１号，在" is still "阿波罗11号在".
    A quote that cuts a number in half is not found there: "阿波罗1" is not in
    "阿波罗11号" and "1.5" is not in "31.5". Words the transcript glues
    together with punctuation, as in "so...we" or "NASA's", may be quoted on
    their own; see _glued_find.
    """
    target = _tokens(span)
    if not target:
        return False
    tokens = _tokens(text)
    n = len(target)
    if any(tokens[i : i + n] == target for i in range(len(tokens) - n + 1)):
        return True
    if any(_unspaced(ch) for ch in span):
        letters, _ = _letters([span])
        return bool(letters) and next(_finds(letters, _text_letters(text)), None) is not None
    return _glued_find(span, text)


# Marks that run on into a figure: "-40", "$5", "5%", "40°C".
_FIGURE_BEFORE = frozenset("-+$£€¥")
_FIGURE_AFTER = frozenset("%‰‱°")
# Marks between two digits: "1.5", "1,000", "1/2", "10:30".
_FIGURE_INNER = frozenset(".,/:")


def _glued_find(span: str, text: str) -> bool:
    """Whether span occurs in text as written, starting and ending on whole
    words and figures. The transcript may glue the next word on with
    punctuation and no space ("so...we", "landed--on", "NASA's"), which the
    word-for-word comparison reads as one word; "Apollo 1" is still not in
    "Apollo 11--", "grew 1" not in "grew 1.5" and "of 5" not in "of 5%"."""
    span, text = _fold(span), _fold(text)
    return bool(span) and next(_glued_starts(span, text), None) is not None


def _glued_starts(span: str, text: str) -> Iterator[int]:
    """Where the folded span occurs in the folded text, as _glued_find
    takes it: starting and ending on whole words and figures."""
    at = text.find(span)
    while at != -1:
        end = at + len(span)
        if not (_cut(span, 0, text, at - 1, -1) or _cut(span, -1, text, end, 1)):
            yield at
        at = text.find(span, at + 1)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_CHAR_MAP).casefold()
    return " ".join(text.split())


def _cut(span: str, edge_at: int, text: str, at: int, step: int) -> bool:
    """Whether the span's edge letter and the text past it at ``at`` (going
    ``step`` away from the span) are one word or one figure."""
    if not 0 <= at < len(text):
        return False
    edge, neighbor = span[edge_at], text[at]
    inner = span[edge_at - step] if len(span) > 1 else ""
    beyond = text[at + step] if 0 <= at + step < len(text) else ""
    if _in_word(edge) and _in_word(neighbor):
        # A Latin word next to Chinese or Japanese letters is a word edge,
        # but a digit next to a digit is one figure.
        return not _unspaced(neighbor) or (edge.isnumeric() and neighbor.isnumeric())
    if edge.isnumeric():
        marks = _FIGURE_BEFORE if step < 0 else _FIGURE_AFTER
        return neighbor in marks or (neighbor in _FIGURE_INNER and beyond.isnumeric())
    # The span ends on the "." of "1.5" or starts on it.
    return edge in _FIGURE_INNER and inner.isnumeric() and neighbor.isnumeric()


def _in_word(char: str) -> bool:
    # A vowel sign or other combining mark belongs to the letter before it:
    # "कर" is not a whole word of "करोड़", nor is "करो".
    return char.isalnum() or unicodedata.category(char).startswith("M")


@functools.lru_cache(maxsize=4)
def _text_letters(text: str) -> str:
    # parse_claims checks every claim against the same transcript text, so
    # its letters are worked out once, not once per claim.
    return _letters([text])[0]


def span_bounds(
    words: list[dict[str, Any]], span: str, near: float | None = None
) -> tuple[float, float] | None:
    """Return start/end of the word sequence that equals span.

    When the span occurs more than once, pick the occurrence whose start is
    closest to ``near`` (if given), else the first one.
    """
    target = tuple(_tokens(span.strip()))
    if not target:
        return None
    texts = tuple(str(word.get("word", "")).strip() for word in words)
    tokens, owner, starts = _word_tokens(texts)
    n = len(target)
    best: tuple[float, float] | None = None
    for i in starts.get(target[0], ()):
        if i + n > len(tokens):
            break
        if tokens[i : i + n] == target:
            first, last = words[owner[i]], words[owner[i + n - 1]]
            bounds = float(first["start"]), float(last["end"])
            if near is None:
                return bounds
            if best is None or abs(bounds[0] - near) < abs(best[0] - near):
                best = bounds
    if best is None and any(_unspaced(ch) for ch in span):
        return _unspaced_bounds(words, span, near)
    if best is None:
        return _glued_bounds(words, texts, span, near)
    return best


def _glued_bounds(
    words: list[dict[str, Any]], texts: tuple[str, ...], span: str, near: float | None
) -> tuple[float, float] | None:
    """span_bounds for a quote that ends where a timed word glues the next
    word on, as in "NASA's" or "so...we": span_in_text keeps such a quote,
    and without this it was timed by the model's guess, not by its words."""
    target = _fold(span)
    if not target:
        return None
    joined, owner = _word_folds(texts)
    best: tuple[float, float] | None = None
    for at in _glued_starts(target, joined):
        first, last = words[owner[at]], words[owner[at + len(target) - 1]]
        bounds = float(first["start"]), float(last["end"])
        if near is None:
            return bounds
        if best is None or abs(bounds[0] - near) < abs(best[0] - near):
            best = bounds
    return best


@functools.lru_cache(maxsize=4)
def _word_folds(texts: tuple[str, ...]) -> tuple[str, tuple[int, ...]]:
    """The timed words folded and joined with spaces, and for each letter
    the word it came from. Worked out once per transcript, like _word_tokens."""
    joined: list[str] = []
    owner: list[int] = []
    for index, text in enumerate(texts):
        folded = _fold(text)
        if not folded:
            continue
        if joined:
            joined.append(" ")
            owner.append(index)
        joined.append(folded)
        owner.extend([index] * len(folded))
    return "".join(joined), tuple(owner)


_Part = tuple[str, str, str]


@functools.lru_cache(maxsize=4)
def _word_tokens(
    texts: tuple[str, ...],
) -> tuple[tuple[_Part, ...], tuple[int, ...], dict[_Part, tuple[int, ...]]]:
    """The timed words' parts in a row, the word each part came from, and
    where each part occurs.

    parse_claims times every claim against the same words, so they are
    split once, not once per claim. The key is the words' text, a tuple,
    so a changed transcript is split again.
    """
    tokens: list[_Part] = []
    owner: list[int] = []
    for index, parts in enumerate(_token_parts(list(texts))):
        tokens.extend(parts)
        owner.extend([index] * len(parts))
    starts: dict[_Part, list[int]] = {}
    for at, token in enumerate(tokens):
        starts.setdefault(token, []).append(at)
    return (
        tuple(tokens),
        tuple(owner),
        {token: tuple(ats) for token, ats in starts.items()},
    )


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
    The marks that make a figure are kept: "3.5亿" is not "35亿", "5%" is
    not "5", "-40度" is not "40度", "3-5亿" is not "35亿" and "1/2" is not
    "12". So are a percent or per-mille sign, a dash before a digit, and a
    mark between two digits other than a thousands comma ("1,000" is
    "1000", but "1,5" stays). They are judged on the joined text without
    spaces, since Whisper may give "3", "." and "5" as three words.
    """
    chars: list[str] = []
    owner: list[int] = []
    # An em dash before a digit is a pause, not a sign: "一个——3名" has
    # "3名". _CHAR_MAP folds it into "-", so it is noted first.
    pause: list[bool] = []
    for index, piece in enumerate(pieces):
        piece = unicodedata.normalize("NFKC", piece)
        for raw in piece:
            for ch in raw.translate(_CHAR_MAP).casefold():
                if not ch.isspace():
                    chars.append(ch)
                    owner.append(index)
                    pause.append(raw in "\u2014\u2015")
    text = "".join(chars)
    kept = []
    kept_owner: list[int] = []
    for at, ch in enumerate(text):
        before = text[at - 1] if at else ""
        after = text[at + 1] if at + 1 < len(text) else ""
        if unicodedata.category(ch).startswith("P") and not (
            ch in "%‰‱"
            or (ch == "-" and after.isdigit() and not pause[at])
            or (before.isdigit() and after.isdigit() and not _thousands(text, at))
        ):
            continue
        kept.append(ch)
        kept_owner.append(owner[at])
    return "".join(kept), kept_owner


def _thousands(text: str, at: int) -> bool:
    """Whether the comma at ``at`` groups thousands, as in "1,000"."""
    digits = text[at + 1 : at + 4]
    return (
        text[at] == ","
        and len(digits) == 3
        and digits.isdigit()
        and not text[at + 4 : at + 5].isdigit()
    )


def _unspaced_bounds(
    words: list[dict[str, Any]], span: str, near: float | None
) -> tuple[float, float] | None:
    """span_bounds for Chinese, Japanese or Thai: match letter by letter."""
    target, _ = _letters([span])
    if not target:
        return None
    joined, owner = _word_letters(tuple(str(word.get("word", "")) for word in words))
    best: tuple[float, float] | None = None
    for at in _finds(target, joined):
        first, last = words[owner[at]], words[owner[at + len(target) - 1]]
        bounds = float(first["start"]), float(last["end"])
        if near is None:
            return bounds
        if best is None or abs(bounds[0] - near) < abs(best[0] - near):
            best = bounds
    return best


@functools.lru_cache(maxsize=4)
def _word_letters(pieces: tuple[str, ...]) -> tuple[str, tuple[int, ...]]:
    # Like _text_letters: the timed words' letters are worked out once per
    # transcript, not once per claim.
    joined, owner = _letters(list(pieces))
    return joined, tuple(owner)


def _finds(target: str, joined: str) -> Iterator[int]:
    """Where target occurs in joined (both from _letters) without cutting a
    number: "阿波罗1" is not found in "阿波罗11号", "气温4" not in "气温40度"
    and "1.5" not in "31.5", since each names another figure."""
    at = joined.find(target)
    while at != -1:
        end = at + len(target)
        if not (
            _joins_number(target[0], joined[at - 1] if at else "", before=True)
            or _joins_number(target[-1], joined[end] if end < len(joined) else "")
        ):
            yield at
        at = joined.find(target, at + 1)


def _joins_number(edge: str, neighbor: str, before: bool = False) -> bool:
    # _letters keeps only the marks that make a figure ("." or "," between
    # digits, "-" before one, "%"), so a digit next to a digit or to such a
    # mark is part of a longer figure.
    # A plus or currency sign, or a degree sign, is not punctuation but
    # still makes a figure: "40度" is not "+40度". A percent or degree sign
    # before the quote ends the figure before it: "5%，3年" has "3年".
    if before and neighbor in _FIGURE_AFTER:
        return False
    return edge.isnumeric() and (
        neighbor.isnumeric()
        or neighbor in _FIGURE_BEFORE
        or neighbor in _FIGURE_AFTER
        or unicodedata.category(neighbor[:1] or "L").startswith("P")
    )

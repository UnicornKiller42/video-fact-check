"""Parse atomic factual claims from a model response."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from vfc.quotes import fold_whitespace
from vfc.timestamps import span_bounds, span_in_text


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


# Where a JSON object can start: "{" then a key or "}". Prose such as "{1}"
# or "{source}" is skipped without a try.
_OBJECT_START = re.compile(r'\{\s*["}]')
_MAX_OBJECT_TRIES = 20


def first_json_object(text: str) -> Any:
    """The first JSON object in text, ignoring prose before or after it.

    A model often adds a note after its JSON, such as "See {source}." Cutting
    at the last "}" would take that note in and make the reply unreadable.
    Raises ValueError when no object can be read.

    A reply cut off or broken partway is unreadable: an object nested inside
    it, or written inside one of its strings, is not the reply, and nor is
    anything after an object that never closes. Only a few starts are
    tried, as each failed try reads up to the length of the text.
    """
    decoder = json.JSONDecoder()
    position = 0
    for _ in range(_MAX_OBJECT_TRIES):
        match = _OBJECT_START.search(text, position)
        if not match:
            break
        try:
            return decoder.raw_decode(text, match.start())[0]
        except json.JSONDecodeError as exc:
            if exc.msg.startswith("Unterminated string"):
                break
            if _has_first_key(text, match):
                # A real object that broke: what is nested in it is skipped.
                # The break can come before a nested object, so the scan goes
                # on after the broken object's closing "}", not the break.
                position = _after_broken(text, match, exc.pos)
                if position is None:
                    break
            else:
                # Prose such as 'a stray {" here': its "string" ran on into
                # the reply, so the next try starts right after this "{".
                position = match.start() + 1
    return json.loads(text)


_KEY_COLON = re.compile(r"\s*:")


def _has_first_key(text: str, match: re.Match) -> bool:
    """True when the "{" at match is followed by a string and a ":"."""
    quote = match.end() - 1
    if text[quote] != '"':
        return False
    try:
        end = json.decoder.scanstring(text, quote + 1)[1]
    except ValueError:
        return False
    return _KEY_COLON.match(text, end) is not None


# Where a list of objects can start. An empty "[]" is not looked for: prose
# such as "evidence is []" before the real reply would be read as no claims.
_LIST_START = re.compile(r"\[\s*\{")


def _bare_claim_list(text: str) -> list | None:
    """The reply's claims when it is a list alone, as models often send
    instead of {"claims": [...]}; None when an object comes first or the
    list cannot be read. Raises ClaimsParseError when a list of objects
    with keys is broken or cut off partway."""
    listed = _LIST_START.search(text)
    if not listed:
        return None
    # A '{"' in prose with no key and colon after it is no object: counted,
    # it made the list read as its first claim, and every claim was lost.
    for start in _OBJECT_START.finditer(text, 0, listed.start()):
        if text[start.end() - 1] == "}" or _has_first_key(text, start):
            return None
    try:
        data = json.JSONDecoder().raw_decode(text, listed.start())[0]
    except json.JSONDecodeError as exc:
        # Read as its first claim object, a broken list gave no claims, so
        # the run said none were found when the reply was unreadable.
        first = _OBJECT_START.match(text, listed.end() - 1)
        if first and _has_first_key(text, first):
            raise ClaimsParseError("claim response is not valid JSON") from exc
        return None
    return data if isinstance(data, list) else None


# A JSON string, a bracket, or a quote that opens a string with no end.
_BRACKET_TOKEN = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"|[{}\[\]]|"')


def _object_end(text: str, start: int) -> int | None:
    """Where the object or list that opens at start closes, counting the
    brackets outside its strings; None when it never closes."""
    depth = 0
    for token in _BRACKET_TOKEN.finditer(text, start):
        mark = token.group()
        if mark == '"':
            return None
        if mark in "{[":
            depth += 1
        elif mark in "}]":
            depth -= 1
            if depth == 0:
                return token.end()
    return None


# A "{" at the start of a line, where a model begins its reply again.
_LINE_OBJECT = re.compile(r"^\{", re.MULTILINE)


def _after_broken(text: str, match: re.Match, broke: int) -> int | None:
    """Where the scan goes on after the object at match broke at broke:
    after its closing "}", or, when it never closes, at the next line that
    starts with "{". None when there is neither.

    A note such as 'The format is `{"verdict": ...`' or a reply begun and
    dropped never closes, and the whole reply after it on its own line was
    lost. An object nested in a broken one on the same line, or indented
    under it, is still skipped.
    """
    end = _object_end(text, match.start())
    if end is not None:
        return max(match.start() + 1, end)
    line = _LINE_OBJECT.search(text, max(match.start() + 1, broke))
    return line.start() if line else None


def _claims_object(text: str) -> dict | None:
    """The first {"claims": ...} object in text that is not nested in
    another object, or None.

    A format example such as [{"text": "claim", "start": 0.0}, ...] holds
    whole objects before the part that breaks it; read as the first object,
    such an example hid the real claims after it. Objects without a
    "claims" key are passed over, and so is what is nested in them or in
    an object that broke, as with first_json_object.
    """
    decoder = json.JSONDecoder()
    position = 0
    for _ in range(_MAX_OBJECT_TRIES):
        match = _OBJECT_START.search(text, position)
        if not match:
            break
        try:
            data, end = decoder.raw_decode(text, match.start())
        except json.JSONDecodeError as exc:
            if exc.msg.startswith("Unterminated string"):
                break
            if _has_first_key(text, match):
                # The break can come before an object nested in this one,
                # so the scan goes on after its closing "}", not the break.
                position = _after_broken(text, match, exc.pos)
                if position is None:
                    break
            else:
                position = match.start() + 1
            continue
        if isinstance(data, dict) and "claims" in data:
            return data
        position = end
    return None


def _fenced_claims(text: str) -> dict | None:
    """The first ``` block that holds a "claims" object or a list of claims,
    when the reply has more than one block; None otherwise.

    The model may show an example or a quoted snippet as JSON in a block
    before its claims, and that first object has no "claims" key.
    """
    starts = list(re.finditer(r"```(?:json)?\s*(?=\{|\[\s*\{)", text))
    if len(starts) < 2:
        return None
    for start in starts:
        rest = text[start.end():]
        try:
            if rest.startswith("["):
                data = json.JSONDecoder().raw_decode(rest)[0]
            else:
                data = first_json_object(rest)
        except ValueError:
            continue
        if isinstance(data, list):
            return {"claims": data}
        if isinstance(data, dict) and "claims" in data:
            return data
    return None


def _extract_json(raw: str) -> dict:
    text = (raw or "").strip()
    data = _fenced_claims(text)
    if data is not None:
        return data
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    # Read as the first object, a bare list gave its first claim, which has
    # no "claims" key, so every claim was lost.
    try:
        items = _bare_claim_list(text)
    except ClaimsParseError:
        # The broken list may only show the format, with the real
        # {"claims": [...]} after it; without one the reply is unreadable.
        data = _claims_object(text)
        if data is not None:
            return data
        raise
    if items is not None:
        return {"claims": items}
    try:
        data = first_json_object(text)
    except ValueError as exc:
        raise ClaimsParseError("claim response is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ClaimsParseError("claim response must be a JSON object")
    return data


# "1h2m3s", "1m30s", "90s", "2 min 5 sec": a form models sometimes use.
_UNIT_TIME = re.compile(
    r"(?:(\d+(?:\.\d+)?)\s*h(?:ours?|rs?)?)?\s*"
    r"(?:(\d+(?:\.\d+)?)\s*m(?:in(?:utes?|s)?)?)?\s*"
    r"(?:(\d+(?:\.\d+)?)\s*s(?:ec(?:onds?|s)?)?)?",
    re.IGNORECASE,
)
# "12,5", "1m2,5s" or "0:01:02,500" (as in SRT subtitles): a decimal comma.
_DECIMAL_COMMA = re.compile(r"(?<=\d),(?=\d)")


def _unit_time(text: str) -> float | None:
    match = _UNIT_TIME.fullmatch(text)
    if not match or not any(match.groups()):
        return None
    hours, minutes, secs = (float(group or 0) for group in match.groups())
    return hours * 3600 + minutes * 60 + secs


def parse_time(value: Any) -> float | None:
    """Seconds from a number, "12.5", "12,5", "0:05", "1:02:03.5" or "1h2m3s".

    In a time with colons, each part after the first may be 60 at most:
    "75:00" is 4500 s and "0:60" is 60 s, but "1:75" and "1:99:00" are
    unreadable.
    None if unreadable.
    """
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
        if "." not in text and text.count(",") == 1:
            text = _DECIMAL_COMMA.sub(".", text)
        unit_seconds = _unit_time(text)
        if unit_seconds is not None:
            text = repr(unit_seconds)
        parts = text.split(":")
        if len(parts) > 3:
            return None
        try:
            numbers = [float(part) for part in parts]
        except ValueError:
            return None
        # A minus sign anywhere makes the time unreadable: "-0:05" is not
        # 5 s, though its "-0" part is not below zero as a number.
        if any(part.strip().startswith("-") for part in parts):
            return None
        # Minutes and seconds run to 59: "1:75" is a malformed time, not
        # 135 s. The leading part may be any size, as in "75:00". Exactly
        # 60 is allowed: 59.96 s rounded to whole or tenth seconds is
        # written "0:60" or "0:60.0", and adding up the parts reads it right.
        if any(not number <= 60 for number in numbers[1:]):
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


def _field_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


# Why parse_claims left a claim out; stored as "reason" in skipped_claims.
SKIP_QUOTE_NOT_FOUND = "quote_not_found"
SKIP_NO_QUOTE = "no_quote"
SKIP_NO_TIME = "no_time"
SKIP_NO_TEXT = "no_text"

# Longest time a model's guess may name when no timed word gives the end of
# the video: a week, longer than any video or recording vfc is run on.
MAX_MODEL_SECONDS = 7 * 24 * 3600.0


def parse_claims(
    raw: str,
    transcript: dict,
    max_claims: int | None = None,
    skipped: list[dict] | None = None,
) -> list[Claim]:
    """Claims from the model's reply that are found in the transcript.

    A factual claim that is left out is added to skipped (when given) as
    {"text": ..., "reason": ...}, with one of the SKIP_* reasons, so the
    report can say which claims were left out and why.
    """
    data = _extract_json(raw)
    items = data.get("claims") or []
    # One claim is often written as an object, not a list of one.
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        raise ClaimsParseError("claims must be a JSON list")
    full = fold_whitespace(transcript_text(transcript))
    words = list(transcript.get("words") or [])
    ends = [parse_time(word.get("end")) for word in words if isinstance(word, dict)]
    last_end = max((end for end in ends if end), default=None)
    claims: list[Claim] = []
    left_out: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        # "Opinion." or "**opinion**" is still an opinion, as with verdicts.
        kind = re.sub(r"^[\W_]+|[\W_]+$", "", str(item.get("kind") or "").lower())
        if kind == "opinion":
            continue
        # A list or number is not a quote or a claim: str() would put
        # "['a', 'b']" in the report, so it counts as missing.
        span = _field_text(item.get("transcript_span"))
        text = _field_text(item.get("text"))
        if not span or not text:
            if text or span:
                reason = SKIP_NO_QUOTE if not span else SKIP_NO_TEXT
                left_out.append({"text": text or span, "reason": reason})
            continue
        # The model often changes case or drops a comma when it copies the
        # span. Those words are still in the video, so the claim is kept.
        # span_in_text compares whole words (or, in Chinese, Japanese or
        # Thai, whole figures), the way span_bounds times them: a plain
        # substring test let "Apollo 1" through in "Apollo 11".
        if not span_in_text(span, full):
            left_out.append({"text": text, "reason": SKIP_QUOTE_NOT_FOUND})
            continue
        start = parse_time(item.get("start"))
        end = parse_time(item.get("end"))
        bounds = span_bounds(words, span, near=start)
        if bounds is not None:
            start, end = bounds
        if start is None or end is None:
            left_out.append({"text": text, "reason": SKIP_NO_TIME})
            continue
        if bounds is None:
            # The model's own guess: keep it inside the video and in order,
            # or the report shows "0:30–0:10" or links past the end.
            if last_end is not None:
                start, end = min(start, last_end), min(end, last_end)
            elif start > MAX_MODEL_SECONDS:
                # No timed words give the video's end, and a start such as
                # 1e300 was shown as a 300-digit timestamp and deep link.
                left_out.append({"text": text, "reason": SKIP_NO_TIME})
                continue
            if end > MAX_MODEL_SECONDS:
                end = start
            end = max(end, start)
        claims.append(
            Claim(
                text=text,
                transcript_span=span,
                start=start,
                end=end,
            )
        )
    kept = dedupe_claims(claims)[: max_claims if max_claims is not None else None]
    if skipped is not None:
        # The model may list a claim it could not place more than once; the
        # report names it once, with the first reason, and counts it once.
        # A claim that another copy placed is checked (or cut by max_claims),
        # so it is not left out, even when dedup merged that copy into a
        # fuller claim.
        seen = {_skip_key(entry) for entry in skipped}
        seen.update(_claim_key(claim.text) for claim in claims)
        for entry in left_out:
            key = _skip_key(entry)
            if key not in seen:
                seen.add(key)
                skipped.append(entry)
    return kept


def _claim_key(text: str) -> tuple[str, ...]:
    """The words of a claim as claim dedup sees them: case and punctuation aside."""
    words = tuple(word.casefold() for word in _words(text))
    return words or (fold_whitespace(text).casefold(),)


def _skip_key(entry: Any) -> tuple[str, ...]:
    text = entry.get("text") if isinstance(entry, dict) else entry
    return _claim_key(str(text or ""))


_CONTRACTIONS = re.compile(r"\b(?:(can)not|(ca)n['’]t|(wo)n['’]t)\b", re.IGNORECASE)
_NT = re.compile(r"n['’]t\b", re.IGNORECASE)


def _not(match: re.Match[str]) -> str:
    """" not", in capitals when the contraction was ("ISN'T" -> "IS NOT")."""
    return " NOT" if match.group(0).isupper() else " not"


def _expand_contraction(match: re.Match[str]) -> str:
    if match.group(1):  # "cannot" -> "can not"
        return match.group(1) + _not(match)
    if match.group(2):  # "can't" -> "can not"
        return match.group(2) + ("N" if match.group(2)[-1].isupper() else "n") + _not(match)
    will = {"WO": "WILL", "Wo": "Will"}.get(match.group(3), "will")
    return will + _not(match)  # "won't" -> "will not"


def _word_spans(text: str) -> list[tuple[str, str]]:
    """Each word with the text between it and the previous word.

    Words are in any script: with [a-z0-9] only, a Russian or Hebrew claim
    kept just its digits, and two different claims with the same number
    looked like one. "Café" stays one word instead of "caf". Vowel signs
    and other combining marks (category M) stay inside the word, so Hindi
    "असुरक्षित" is not split at its vowel signs into pieces it shares
    with "सुरक्षित". Case is kept; "isn't" gives "is" and "not", and
    "cannot", "can't" and "won't" give "can not" and "will not".
    """
    normalized = unicodedata.normalize("NFKC", text)
    normalized = _NT.sub(_not, _CONTRACTIONS.sub(_expand_contraction, normalized))
    spans: list[tuple[str, str]] = []
    word: list[str] = []
    gap: list[str] = []
    for ch in normalized:
        if ch.isalnum() or unicodedata.category(ch).startswith("M"):
            word.append(ch)
            continue
        if word:
            spans.append(("".join(word), "".join(gap)))
            word, gap = [], []
        gap.append(ch)
    if word:
        spans.append(("".join(word), "".join(gap)))
    return spans


def _words(text: str) -> list[str]:
    return [word for word, _ in _word_spans(text)]


def _tokens(text: str) -> set[str]:
    words = [word.casefold() for word in _words(text)]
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
# "bn", "m" and "k" right after a figure scale it: "$2.5bn" is not "$2.5m".
# After a space only "bn", "mn" and "tn" do: "2.5 m" and "401(k)" are a
# length and a pension plan, not 2,500,000 and 401,000.
_SHORT_SCALES = {"k": 1_000, "m": 1_000_000, "mn": 1_000_000, "bn": 1_000_000_000, "b": 1_000_000_000, "tn": 1_000_000_000_000}
_SPACED_SHORT_SCALES = {"mn", "bn", "tn"}
_SCALED_TOKEN = re.compile(r"^(\d+)(k|m|mn|bn|b|tn)$")


def _is_number_word(word: str) -> bool:
    return (
        word in _UNITS
        or word in _TENS
        or word in _SCALES
        or word in {"hundred", "dozen"}
    )


def _format_figure(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


_AMBIGUOUS_DOT = re.compile(r"^[1-9]\d{0,2}\.\d{3}$")


def _number_value(token: str) -> float:
    """"1,000" and "1,234.5" are read with thousands commas; "1,5" and
    "12,75" with a decimal comma, so "1,5 Mio" is not "15 Mio".

    "2.500" is 2,500 in German and 2.5 in English. Read as 2.5 it equals the
    German decimal comma "2,50", so it is kept as text: "2,50 Euro" and
    "2.500 Euro" stay apart."""
    if "," not in token:
        if _AMBIGUOUS_DOT.match(token):
            raise ValueError(token)
        return float(token)
    groups = token.split(",")
    if all(len(group.split(".")[0]) == 3 for group in groups[1:]):
        return float(token.replace(",", ""))  # "1,000" -> 1000
    if len(groups) == 2 and "." not in token:
        return float(token.replace(",", "."))  # "1,5" -> 1.5
    raise ValueError(token)


def _figures(text: str) -> set[str]:
    """Figures in a claim, with number words written as digits.

    "twelve", "a dozen" and "12" all give "12"; "25 billion" and
    "twenty-five billion" both give "25000000000". Tokens that mix letters
    and digits ("covid19") are kept as they are.
    """
    # Digits from any script ("٣٨٤", "३८४", "３８４") are read as 0-9 first;
    # otherwise they are dropped and two claims with different figures
    # look the same.
    text = "".join(
        str(unicodedata.decimal(ch)) if ch.isdecimal() else ch
        for ch in unicodedata.normalize("NFKC", text)
    )
    matches = list(re.finditer(r"[a-z0-9]+(?:[.,]\d+)*", text.lower()))
    tokens = [match.group(0) for match in matches]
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
                current = _number_value(token)
            except ValueError:  # "1.2.3", "1,5,6"
                figures.add(token)
            else:
                active = True
        elif (
            token in _SHORT_SCALES
            and active
            and _NUMBER_TOKEN.match(previous)
            and (token in _SPACED_SHORT_SCALES or matches[index].start() == matches[index - 1].end())
        ):
            # "2.5bn" is read as "2.5" and "bn"; "2.5 bn" too.
            total += current * _SHORT_SCALES[token]
            current = 0.0
        elif scaled := _SCALED_TOKEN.match(token):  # "3bn", "40m"
            flush()
            # float: a 400-digit figure would not fit when made a float later.
            figures.add(_format_figure(float(scaled.group(1)) * _SHORT_SCALES[scaled.group(2)]))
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


# Explicit negation words. A claim that differs from another by one of these
# says the opposite, however many words the two share.
_NEGATIONS = {
    "not", "no", "never", "none", "nobody", "nothing", "neither", "nor", "cannot",
    "nicht", "kein", "keine", "keinen", "keinem", "keiner", "nie", "niemals",
    "ne", "pas", "jamais", "nunca",
    "не", "нет", "никогда",
    "नहीं", "न", "मत",
    "لا", "ليس", "لم", "لن",
    "לא", "אין",
}


def _negation_indexes(spans: list[tuple[str, str]]) -> list[int]:
    """Positions of negation words in a claim. "No." before a number ("No. 10
    Downing Street") is short for "number" and does not count."""
    found = []
    for index, (word, _) in enumerate(spans):
        folded = word.casefold()
        if folded not in _NEGATIONS:
            continue
        following = spans[index + 1] if index + 1 < len(spans) else None
        if (
            folded == "no"
            and following is not None
            and following[1].strip().startswith(".")
            and following[0].isdecimal()
        ):
            continue
        found.append(index)
    return found


def _negations(text: str) -> set[str]:
    spans = _word_spans(text)
    return {spans[index][0].casefold() for index in _negation_indexes(spans)}


# Words skipped when looking for what a negation applies to: "no evidence"
# and "not any evidence" both deny "evidence".
_NEGATION_FILLERS = {"a", "an", "the", "any", "ever", "even", "been", "be", "at", "all", "one"}


def _negated_words(text: str) -> set[str]:
    """The word each negation applies to: "safe" in "is not safe"."""
    spans = _word_spans(text)
    words = [word.casefold() for word, _ in spans]
    scoped = set()
    for index in _negation_indexes(spans):
        for word in words[index + 1 :]:
            if word not in _NEGATIONS and word not in _NEGATION_FILLERS:
                scoped.add(word)
                break
    return scoped


# Common English words that start a sentence. Capitalised there, they are not
# names: "Studies show ..." and "Research shows ..." say the same thing.
# Words that change what a claim says when swapped are left out and still
# count: pronouns ("We won" / "They won"), quantifiers ("Most" / "Few",
# "All" / "Some"), times ("Before" / "After", "Today" / "Yesterday"),
# "First" / "Last", "With" / "Without", "If" / "Because" and "Only".
_SENTENCE_STARTERS = frozenset(
    """
    a an the this that these those it its there here
    in on at by for from of to into about
    while when where why how what which who whose as so and but
    or yet also still however thus therefore meanwhile
    yes no not such one two three new recent
    recently according actually basically just even well overall
    study studies research researchers report reports reported survey surveys
    data evidence analysis analyses experts expert scientists scientist doctors
    doctor officials people critics observers analysts sources authorities
    """.split()
)


def _names(text: str) -> set[str]:
    """Words that may name something: capitalised words ("Delhi", "NASA")
    and words in scripts without capital letters (Hindi, Arabic, Hebrew),
    where a name cannot be told from any other word.

    A capital that only starts a sentence (the first word, or one after ".",
    "!" or "?") is not a name when the word is a common sentence start such
    as "Studies", "Experts" or "The"; "China" and "NASA" still are.
    """
    names = set()
    for index, (word, gap) in enumerate(_word_spans(text)):
        folded = word.casefold()
        if word[0].isupper():
            sentence_start = index == 0 or any(ch in ".!?" for ch in gap)
            acronym = len(word) > 1 and word.isupper()
            if sentence_start and not acronym and folded in _SENTENCE_STARTERS:
                continue
            names.add(folded)
        elif any(ch.isalpha() for ch in word) and all(
            not ch.isalpha() or ch.lower() == ch.upper() for ch in word
        ):
            names.add(folded)
    return names


# Words that join names into one group whose order does not matter:
# "NASA and ESA" is "ESA and NASA".
_NAME_JOINERS = {"and", "or", "und", "oder", "et", "ou", "y", "o", "и", "или", "और", "या", "و", "ו"}


def _list_links_ok(links: list[str]) -> bool:
    """Whether names joined by these links form a list such as "NASA and
    ESA", "NASA & ESA" or "NASA, ESA, and JAXA". "Brazil, Argentina" and
    "Brazil, and Argentina" alone more often end one clause and start the
    next ("Germany beat Brazil, Argentina beat Chile")."""
    *commas, last = links
    if any(link != "," for link in commas) or last == ",":
        return False
    return last != ",and" or bool(commas)


def _name_blocks(
    text: str, shared: set[str], words: frozenset[str] = frozenset()
) -> list[list[str]]:
    """The shared names in the order they are mentioned, a list of names
    ("NASA and ESA", "NASA, ESA, and JAXA") as one block and every other
    mention as a block of its own. Each of the given words is a block of
    its own too, marked with a leading space ([" beat"]) so it is never
    taken for a name."""
    lists: list[tuple[list[str], list[str]]] = []  # names, links between them
    previous = ""  # "name", "joiner" (a name, then "and") or ""
    joiner_gap = ""
    for word, gap in _word_spans(text):
        folded = word.casefold()
        if folded in _NAME_JOINERS and previous == "name" and gap.strip() in ("", ","):
            previous = "joiner"  # checked first: in Hindi "और" is also a "name"
            joiner_gap = gap.strip()
        elif folded in shared:
            if previous == "joiner":
                lists[-1][1].append(joiner_gap + "and")
                lists[-1][0].append(folded)
            elif previous == "name" and gap.strip() in (",", "&"):
                lists[-1][1].append(gap.strip())
                lists[-1][0].append(folded)
            else:
                lists.append(([folded], []))
            previous = "name"
        else:
            if folded in words:
                lists.append(([" " + folded], []))
            previous = ""
    blocks: list[list[str]] = []
    for names, links in lists:
        if len(names) > 1 and _list_links_ok(links):
            blocks.append(names)
        else:
            blocks.extend([name] for name in names)
    return blocks


def _first_mentions(blocks: list[list[str]]) -> dict[str, int]:
    first: dict[str, int] = {}
    position = -1
    for block in blocks:
        if block[0].startswith(" "):  # a word, not a name
            continue
        position += 1
        for name in block:
            first.setdefault(name, position)
    return first


def _between_names(blocks: list[list[str]]) -> list[list[str]]:
    """The blocks from the first name to the last one: words before or after
    every name ("In 2014 Germany beat Brazil") may move without changing
    who did what."""
    named = [index for index, block in enumerate(blocks) if not block[0].startswith(" ")]
    return blocks[named[0] : named[-1] + 1] if named else []


def _embeds(inner: list[list[str]], outer: list[list[str]]) -> bool:
    """Whether outer mentions the names of inner in inner's order, with any
    other mentions in between: "Germany beat Brazil" is in "Germany beat
    Brazil, a result Germany celebrated". Names in one list may come in
    any order. Each mention is matched to the earliest one in outer that
    is not used yet and not before the previous block."""
    mentions: dict[str, list[int]] = {}
    for position, block in enumerate(outer):
        for name in block:
            mentions.setdefault(name, []).append(position)
    pointer: dict[str, int] = {}
    floor = 0
    for block in inner:
        highest = floor
        for name in block:
            positions = mentions.get(name, [])
            index = pointer.get(name, 0)
            while index < len(positions) and positions[index] < floor:
                index += 1
            if index == len(positions):
                return False
            pointer[name] = index + 1
            highest = max(highest, positions[index])
        floor = highest
    return True


def _inverted(left: dict[str, int], right: dict[str, int]) -> bool:
    """True when two names come in one order in left and the other in right.
    Sorted once instead of comparing every pair, which took seconds on
    claims with thousands of capitalised words."""
    placed = sorted(left.keys() & right.keys(), key=left.__getitem__)  # "and" has no place
    highest = None  # highest right position among names placed earlier in left
    index = 0
    while index < len(placed):
        end = index
        while end < len(placed) and left[placed[end]] == left[placed[index]]:
            end += 1
        tied = [right[name] for name in placed[index:end]]
        if highest is not None and min(tied) < highest:
            return True
        highest = max(tied) if highest is None else max(highest, *tied)
        index = end
    return False


def _names_reordered(left: str, right: str) -> bool:
    """True when two names come in the opposite order: "Germany beat Brazil"
    is not "Brazil beat Germany". Later mentions count too: "Brazil said
    Germany beat Brazil" is not "Brazil said Brazil beat Germany"."""
    shared = _names(left) & _names(right)
    if len(shared) < 2:
        return False
    # Words both claims share, other than names, count as mentions too, so
    # the verb between two names is matched as well: "Germany beat Brazil"
    # has its names in order inside "Germany said Brazil beat Germany", but
    # not its "beat" between them.
    words = frozenset((_tokens(left) & _tokens(right)) - _names(left) - _names(right))
    left_blocks = _name_blocks(left, shared, words)
    right_blocks = _name_blocks(right, shared, words)
    if _inverted(_first_mentions(left_blocks), _first_mentions(right_blocks)):
        return True
    # Later mentions: one claim's names must come, in order, inside the
    # other's. Comparing only the last mentions kept "Germany beat Brazil"
    # apart from "Germany beat Brazil, a result Germany celebrated".
    return not (
        _embeds(_between_names(left_blocks), right_blocks)
        or _embeds(_between_names(right_blocks), left_blocks)
    )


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
    # "X is safe" and "X is not safe" are opposite claims.
    # Only whether a claim is negated counts: "no", "not", "never" and
    # "cannot" say the same thing.
    if bool(_negations(left.text)) != bool(_negations(right.text)):
        return False
    # "X is not safe but effective" and "X is safe but not effective" share
    # every word; the negation moved to another word they both have.
    left_negated = _negated_words(left.text)
    right_negated = _negated_words(right.text)
    if (
        left_negated != right_negated
        and left_negated - right_negated <= right_tokens
        and right_negated - left_negated <= left_tokens
    ):
        return False
    # "A beat B" and "B beat A" share every word too.
    if _names_reordered(left.text, right.text):
        return False
    # A word that only one claim has makes it fuller, and the fuller claim is
    # the one kept. A word swapped for another is a different claim when
    # either word may be a name: "the capital of India is Delhi" is not
    # "... is Mumbai". Swapped lower-case words in Latin, Cyrillic or Greek
    # script are left to the similarity score.
    left_only = left_tokens - right_tokens
    right_only = right_tokens - left_tokens
    if left_only and right_only and (
        left_only & _names(left.text) or right_only & _names(right.text)
    ):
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

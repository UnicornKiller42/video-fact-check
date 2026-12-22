"""Keep only quotes that appear verbatim in fetched page text."""

from __future__ import annotations

import re
import unicodedata

# Typographic variants that the model and the page often disagree on.
_CHAR_MAP = str.maketrans(
    {
        "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
        "\u2032": "'",
        "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
        "\u2033": '"',
        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
        "\u2014": "-", "\u2015": "-", "\u2212": "-",
        "\u00a0": " ", "\u202f": " ",
        # Invisible characters: drop them.
        "\u00ad": None, "\u200b": None, "\u200c": None, "\u200d": None,
        "\u2060": None, "\ufeff": None,
    }
)

# A word broken by a hyphen at a line end ("sus-\ntainable").
_LINE_HYPHEN = re.compile(r"(?<=\w)-[ \t]*\r?\n\s*(?=\w)")


def fold_whitespace(text: str) -> str:
    return " ".join(text.split())


def normalise(text: str) -> str:
    """Fold typography so curly/straight quotes, dashes and odd spaces match."""
    return fold_whitespace(unicodedata.normalize("NFKC", text).translate(_CHAR_MAP))


def _page_variants(page_text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", page_text).translate(_CHAR_MAP)
    joined = fold_whitespace(_LINE_HYPHEN.sub("", text))
    # Also keep the hyphen, for real compounds that happen to break at a
    # line end ("well-\nknown").
    kept = fold_whitespace(_LINE_HYPHEN.sub("-", text))
    return [joined] if joined == kept else [joined, kept]


def quote_in_page(quote: str, page_text: str) -> bool:
    folded = normalise(quote)
    if not folded:
        return False
    pages = _page_variants(page_text)
    # The hyphen-kept page is only for quotes with a compound hyphen; without
    # one it would let a quote start on the second half of a broken word.
    if "-" not in folded:
        pages = pages[:1]
    return any(_whole_word_find(folded, page) for page in pages)


# Scripts written without spaces between words: Chinese, Japanese, Thai,
# Lao, Khmer and Burmese. Any two letters in them may be a word edge.
_UNSPACED_NAMES = ("THAI ", "LAO ", "KHMER ", "MYANMAR ")


def _unspaced(char: str) -> bool:
    if unicodedata.east_asian_width(char) in ("W", "F"):
        return not unicodedata.name(char, "").startswith("HANGUL")
    return unicodedata.name(char, "").startswith(_UNSPACED_NAMES)


def _one_word(edge: str, neighbor: str) -> bool:
    """Whether a quote's first or last letter and the page letter next to it
    are in one word. In an unspaced script only a number is: "一千三" is not
    a whole quote of "一千三百万"."""
    if not edge.isalnum() or not neighbor.isalnum():
        return False
    if _unspaced(edge):
        return edge.isnumeric() and neighbor.isnumeric()
    return True


def _whole_word_find(folded: str, page: str) -> bool:
    # Word-for-word: a hit must not start or end in the middle of a page word.
    start = page.find(folded)
    while start >= 0:
        end = start + len(folded)
        cut_before = start > 0 and _one_word(folded[0], page[start - 1])
        cut_after = end < len(page) and _one_word(folded[-1], page[end])
        if not cut_before and not cut_after:
            return True
        start = page.find(folded, start + 1)
    return False


def filter_quotes(
    evidence: list[dict], pages: dict[str, str]
) -> list[dict]:
    kept: list[dict] = []
    for item in evidence:
        url = item.get("url")
        quote = item.get("quote")
        # The model may give a list or a number as the quote; only text is checked.
        if not isinstance(url, str) or url not in pages or not isinstance(quote, str):
            continue
        if quote_in_page(quote, pages[url]):
            kept.append(dict(item))
    return kept

"""Keep only quotes that appear verbatim in fetched page text."""

from __future__ import annotations


def fold_whitespace(text: str) -> str:
    return " ".join(text.split())


def quote_in_page(quote: str, page_text: str) -> bool:
    folded = fold_whitespace(quote)
    if not folded:
        return False
    return folded in fold_whitespace(page_text)


def filter_quotes(
    evidence: list[dict], pages: dict[str, str]
) -> list[dict]:
    kept: list[dict] = []
    for item in evidence:
        url = item.get("url")
        quote = item.get("quote") or ""
        if not isinstance(url, str) or url not in pages:
            continue
        if quote_in_page(quote, pages[url]):
            kept.append(dict(item))
    return kept

"""Keep only quotes that appear verbatim in fetched page text."""

from __future__ import annotations


def fold_whitespace(text: str) -> str:
    return " ".join(text.split())


def quote_in_page(quote: str, page_text: str) -> bool:
    folded = fold_whitespace(quote)
    if not folded:
        return False
    page = fold_whitespace(page_text)
    # Word-for-word: a hit must not start or end in the middle of a page word.
    start = page.find(folded)
    while start >= 0:
        end = start + len(folded)
        cut_before = folded[0].isalnum() and start > 0 and page[start - 1].isalnum()
        cut_after = folded[-1].isalnum() and end < len(page) and page[end].isalnum()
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
        quote = item.get("quote") or ""
        if not isinstance(url, str) or url not in pages:
            continue
        if quote_in_page(quote, pages[url]):
            kept.append(dict(item))
    return kept

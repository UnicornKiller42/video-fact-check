"""Web search via Tavily, Brave, or DuckDuckGo HTML, plus page fetch."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return " ".join(part.strip() for part in parser.parts if part.strip())


def resolve_search(choice: str | None = None) -> str:
    """Pick a search backend. DuckDuckGo is never the silent fallback."""
    picked = (choice or "").strip().lower() or None
    if picked == "duckduckgo":
        return "duckduckgo"
    if picked == "tavily":
        if not os.environ.get("TAVILY_API_KEY"):
            raise SystemExit("TAVILY_API_KEY is not set.")
        return "tavily"
    if picked == "brave":
        if not (os.environ.get("BRAVE_API_KEY") or os.environ.get("BRAVE_SEARCH_API_KEY")):
            raise SystemExit("BRAVE_API_KEY is not set.")
        return "brave"
    if picked:
        raise SystemExit("search must be tavily, brave, or duckduckgo")
    if os.environ.get("TAVILY_API_KEY"):
        return "tavily"
    if os.environ.get("BRAVE_API_KEY") or os.environ.get("BRAVE_SEARCH_API_KEY"):
        return "brave"
    if os.environ.get("VFC_ALLOW_DDG") == "1":
        return "duckduckgo"
    raise SystemExit(
        "No search key is set. Set TAVILY_API_KEY or BRAVE_API_KEY, "
        "or opt in to DuckDuckGo HTML search with --search duckduckgo or VFC_ALLOW_DDG=1."
    )


def search_backend(choice: str | None = None) -> str:
    return resolve_search(choice)


def search(query: str, limit: int = 5, backend: str | None = None) -> list[dict[str, str]]:
    chosen = resolve_search(backend)
    if chosen == "tavily":
        return _tavily(query, limit)
    if chosen == "brave":
        return _brave(query, limit)
    return _duckduckgo(query, limit)


def _get(url: str, headers: dict[str, str] | None = None) -> str:
    req = urllib.request.Request(
        url,
        headers=headers
        or {"User-Agent": "video-fact-check/1.0 (research; +https://github.com)"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def _post_json(url: str, payload: dict, headers: dict[str, str]) -> dict:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _tavily(query: str, limit: int) -> list[dict[str, str]]:
    body = _post_json(
        "https://api.tavily.com/search",
        {"api_key": os.environ["TAVILY_API_KEY"], "query": query, "max_results": limit},
        {"Content-Type": "application/json"},
    )
    results = []
    for item in body.get("results") or []:
        results.append(
            {
                "url": item.get("url") or "",
                "title": item.get("title") or "",
                "snippet": item.get("content") or "",
            }
        )
    return [item for item in results if item["url"]][:limit]


def _brave(query: str, limit: int) -> list[dict[str, str]]:
    key = os.environ.get("BRAVE_API_KEY") or os.environ.get("BRAVE_SEARCH_API_KEY")
    url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
        {"q": query, "count": str(limit)}
    )
    raw = _get(url, {"Accept": "application/json", "X-Subscription-Token": key or ""})
    body = json.loads(raw)
    results = []
    for item in (body.get("web") or {}).get("results") or []:
        results.append(
            {
                "url": item.get("url") or "",
                "title": item.get("title") or "",
                "snippet": item.get("description") or "",
            }
        )
    return [item for item in results if item["url"]][:limit]


_DDG_LINK = re.compile(
    r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_DDG_SNIP = re.compile(
    r'class="result__snippet"[^>]*>(.*?)</(?:a|td|div)>',
    re.IGNORECASE | re.DOTALL,
)
_TAGS = re.compile(r"<[^>]+>")


def parse_duckduckgo_html(html: str, limit: int = 5) -> list[dict[str, str]]:
    results = []
    snippets = [re.sub(r"\s+", " ", _TAGS.sub(" ", snip)).strip() for snip in _DDG_SNIP.findall(html)]
    for index, match in enumerate(_DDG_LINK.finditer(html)):
        href = match.group(1)
        title = re.sub(r"\s+", " ", _TAGS.sub(" ", match.group(2))).strip()
        url = _unwrap_ddg(href)
        if not url.startswith("http"):
            continue
        snippet = snippets[index] if index < len(snippets) else ""
        results.append({"url": url, "title": title, "snippet": snippet})
        if len(results) >= limit:
            break
    return results


def _unwrap_ddg(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = urllib.parse.parse_qs(parsed.query)
        if qs.get("uddg"):
            return urllib.parse.unquote(qs["uddg"][0])
    return href


_last_ddg = 0.0


def _pause_between_ddg() -> None:
    """Wait 1.5s between DuckDuckGo HTML requests."""
    global _last_ddg
    now = time.monotonic()
    if _last_ddg:
        gap = now - _last_ddg
        if gap < 1.5:
            time.sleep(1.5 - gap)
    _last_ddg = time.monotonic()


def _duckduckgo(query: str, limit: int) -> list[dict[str, str]]:
    _pause_between_ddg()
    url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    html = _get(url)
    return parse_duckduckgo_html(html, limit)


def fetch_page(url: str) -> str:
    html = _get(url)
    return html_to_text(html)

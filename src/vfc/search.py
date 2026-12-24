"""Web search via Tavily, Brave, or DuckDuckGo HTML, plus page fetch."""

from __future__ import annotations

import codecs
import ipaddress
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from html import unescape as html_unescape
from html.parser import HTMLParser

from vfc.errors import NETWORK_ERRORS, ServiceError, service_error, with_retries
from vfc.keys import env_key

_SEARCH_NAMES = {
    "tavily": "Tavily search",
    "brave": "Brave search",
    "duckduckgo": "DuckDuckGo search",
}


# Tags that start a new line or box on the page. Only these put a space
# between the text on either side: inline tags such as <a>, <b> or <sup>
# sit inside a word or sentence, so "<a>Berlin</a>, the" is "Berlin, the".
_BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "body", "br", "caption",
    "center", "dd", "details", "dialog", "dir", "div", "dl", "dt",
    "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3",
    "h4", "h5", "h6", "head", "header", "hgroup", "hr", "html", "img",
    "legend", "li", "listing", "main", "menu", "nav", "ol", "optgroup",
    "option", "p", "pre", "search", "section", "summary", "table", "tbody",
    "td", "tfoot", "th", "thead", "title", "tr", "ul", "xmp",
}


# Elements with no end tag, which hold no text and so hide none.
_VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}

# Elements in whose box a new <li>, <dd> or <dt> starts a nested list
# rather than ending the one around them, as a browser parses them.
_LIST_SCOPE = {
    "applet", "article", "aside", "blockquote", "body", "button", "caption",
    "center", "colgroup", "details", "dialog", "dir", "dl", "fieldset",
    "figcaption", "figure", "footer", "form", "frameset", "h1", "h2", "h3",
    "h4", "h5", "h6", "head", "header", "hgroup", "html", "iframe",
    "listing", "main", "marquee", "menu", "nav", "noembed", "noframes",
    "object", "ol", "plaintext", "pre", "search", "section", "select",
    "summary", "table", "tbody", "td", "template", "textarea", "tfoot", "th",
    "thead", "title", "tr", "ul", "xmp",
}
_TABLE_SCOPE = {"html", "table", "template"}

# What a start tag ends, as a browser ends an element left open: each
# entry is (elements it ends, elements it does not reach past, or None
# when it ends them only as the innermost open element). A new
# <li> ends an open <li> with all inside it, so "<li hidden><p>a<li>b"
# hides only "a"; a block tag ends an open <p>, a <tr> an open row.
_ENDS = [
    ({"p"}, {"applet", "button", "caption", "html", "marquee", "object", "table", "td", "template", "th"}),
    ({"li"}, _LIST_SCOPE),
    ({"dd", "dt"}, _LIST_SCOPE),
    ({"td", "th"}, _TABLE_SCOPE),
    ({"tr", "td", "th"}, _TABLE_SCOPE),
    ({"tbody", "thead", "tfoot", "tr", "td", "th"}, _TABLE_SCOPE),
    ({"option"}, None),
    ({"option", "optgroup"}, None),
    ({"rp", "rt"}, {"html", "ruby", "template"}),
]
# The _ENDS entries each start tag uses: every block tag ends an open <p>.
_ENDED_BY = {tag: [0] for tag in _BLOCK_TAGS - {"br", "img"}}
_ENDED_BY.update({
    "li": [0, 1], "dd": [0, 2], "dt": [0, 2], "td": [0, 3], "th": [0, 3],
    "tr": [0, 4], "tbody": [0, 5], "thead": [0, 5], "tfoot": [0, 5],
    "option": [0, 6], "optgroup": [0, 7], "rp": [8], "rt": [8],
})

# Start tags that leave an open <svg> or <math> for HTML, as a browser
# parses them. Any other start tag inside one, such as an icon's <title>,
# is an SVG or MathML element and ends no HTML element left open.
_BREAKOUT_TAGS = {
    "b", "big", "blockquote", "body", "br", "center", "code", "dd", "div",
    "dl", "dt", "em", "embed", "h1", "h2", "h3", "h4", "h5", "h6", "head",
    "hr", "i", "img", "li", "listing", "menu", "meta", "nobr", "ol", "p",
    "pre", "ruby", "s", "small", "span", "strong", "strike", "sub", "sup",
    "table", "tt", "u", "ul", "var",
}
# A browser ends an open heading at the end tag of any heading.
_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


def _is_hidden(tag, attrs) -> bool:
    """True for an element a browser does not show, nor anything in it.

    hidden="until-found" is left in: a visitor can open it, as with a
    closed <details>. Class names and style sheets are not read.
    """
    found = dict(attrs)
    if tag == "template" or (tag == "dialog" and "open" not in found):
        return True
    if "hidden" in found and (found["hidden"] or "").strip().lower() != "until-found":
        return True
    for rule in (found.get("style") or "").split(";"):
        name, _, value = rule.partition(":")
        value = value.lower().replace("!important", "").strip()
        if (name.strip().lower(), value) in {("display", "none"), ("visibility", "hidden")}:
            return True
    return False


class _TextExtractor(HTMLParser):
    def __init__(self, hide: bool = True) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._hide = hide
        self._skip = 0
        # The open elements, outermost first, each with the place in this
        # list of the first element each _ENDS entry would end, or -1. The
        # elements around a hidden one are kept too, since a tag that ends
        # one of them ends the hidden one inside it. Kept so that each tag
        # costs the same however deep the page leaves elements open.
        self._stack: list[tuple[str, tuple[int, ...]]] = []
        self._open: dict[str, int] = {}
        # The hidden element being read and its place in the stack, or -1.
        self._hidden_tag = ""
        self._hidden_at = -1

    def _push(self, tag: str) -> None:
        above = self._stack[-1][1] if self._stack else (-1,) * len(_ENDS)
        at = len(self._stack)
        reach = tuple(
            (at if was < 0 else was) if tag in ends
            else -1 if stops is None or tag in stops else was
            for (ends, stops), was in zip(_ENDS, above)
        )
        self._stack.append((tag, reach))
        self._open[tag] = self._open.get(tag, 0) + 1

    def _close_from(self, at: int) -> None:
        """Close the open element at place at in the stack, with all inside
        it, and end the hiding when that closed the hidden element."""
        while len(self._stack) > at:
            tag, _ = self._stack.pop()
            self._open[tag] -= 1
        if 0 <= self._hidden_at and at <= self._hidden_at:
            self._hidden_at = -1
            if self._hidden_tag in _BLOCK_TAGS:
                self.parts.append(" ")

    def handle_starttag(self, tag, attrs):
        foreign = self._open.get("svg") or self._open.get("math")
        if self._stack and (tag in _BREAKOUT_TAGS or not foreign):
            reach = self._stack[-1][1]
            ended = [reach[i] for i in _ENDED_BY.get(tag, ()) if reach[i] >= 0]
            if ended:
                self._close_from(min(ended))
        if self._hidden_at < 0:
            if tag in {"script", "style", "noscript"}:
                self._skip += 1
            elif self._hide and tag not in _VOID_TAGS and _is_hidden(tag, attrs):
                self._hidden_tag = tag
                self._hidden_at = len(self._stack)
            if tag in _BLOCK_TAGS:
                self.parts.append(" ")
        if tag not in _VOID_TAGS:
            self._push(tag)

    def handle_endtag(self, tag):
        heading = tag in _HEADINGS and any(self._open.get(h) for h in _HEADINGS)
        if tag not in _VOID_TAGS and (heading or self._open.get(tag)):
            # Ends the element and any left open inside it; </h3> ends an
            # open <h2> as well.
            at = len(self._stack) - 1
            while self._stack[at][0] != tag and not (
                heading and self._stack[at][0] in _HEADINGS
            ):
                at -= 1
            self._close_from(at)
            if self._hidden_at >= 0:
                return
        elif self._hidden_at >= 0:
            # An end tag with no element open to end: a browser drops it.
            return
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1
        elif tag in _BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self._skip and self._hidden_at < 0:
            self.parts.append(data)


def html_to_text(html: str, hide: bool = True) -> str:
    """The page's visible text on one line, words split as a browser shows them.

    With hide=False the text of hidden elements is kept, for a search
    result's title or snippet: a short string, not a page, where a tag
    written as text would otherwise hide every word after it.
    """
    parser = _TextExtractor(hide)
    parser.feed(html)
    parser.close()
    return " ".join("".join(parser.parts).split())


def resolve_search(choice: str | None = None) -> str:
    """Pick a search backend. DuckDuckGo is never the silent fallback."""
    picked = (choice or "").strip().lower() or None
    if picked == "duckduckgo":
        return "duckduckgo"
    if picked == "tavily":
        if not env_key("TAVILY_API_KEY"):
            raise SystemExit("--search tavily needs TAVILY_API_KEY, which is not set.")
        return "tavily"
    if picked == "brave":
        if not (env_key("BRAVE_API_KEY") or env_key("BRAVE_SEARCH_API_KEY")):
            # Either name works, so the message gives both, as README.md does.
            raise SystemExit(
                "--search brave needs BRAVE_API_KEY or BRAVE_SEARCH_API_KEY; neither is set."
            )
        return "brave"
    if picked:
        raise SystemExit("search must be tavily, brave, or duckduckgo")
    if env_key("TAVILY_API_KEY"):
        return "tavily"
    if env_key("BRAVE_API_KEY") or env_key("BRAVE_SEARCH_API_KEY"):
        return "brave"
    if os.environ.get("VFC_ALLOW_DDG") == "1":
        return "duckduckgo"
    # Both Brave names work, so both are named, as for --search brave.
    raise SystemExit(
        "No search key is set. Set TAVILY_API_KEY, BRAVE_API_KEY or BRAVE_SEARCH_API_KEY, "
        "or opt in to DuckDuckGo HTML search with --search duckduckgo or VFC_ALLOW_DDG=1."
    )


def search_backend(choice: str | None = None) -> str:
    return resolve_search(choice)


# Brave refuses a query over 400 characters or 50 words, and Tavily one over
# 400 characters, with an HTTP error that ended the whole run.
MAX_QUERY_CHARS = 400
MAX_QUERY_WORDS = 50


def _plain_word(word: str) -> str:
    """word without the marks Brave and DuckDuckGo read as operators: a
    leading "-" leaves out pages with the word ("-40" dropped every page
    saying 40), and double quotes make an exact phrase."""
    return word.replace('"', "").lstrip("-")


def search_query(text: str) -> str:
    """The claim as a query the search services take: on one line, at most
    MAX_QUERY_WORDS words and MAX_QUERY_CHARS characters, cut between words,
    with no search operators in it."""
    # A lone surrogate, half an emoji the model's reply split, cannot be
    # sent: urlencode refused it, which ended a Brave or DuckDuckGo run. It
    # becomes a space, so it never joins the words on either side.
    text = re.sub("[\ud800-\udfff]", " ", text)
    words = [word for word in map(_plain_word, text.split()) if word][:MAX_QUERY_WORDS]
    query = ""
    for word in words:
        longer = f"{query} {word}" if query else word
        if len(longer) > MAX_QUERY_CHARS:
            break
        query = longer
    # A single word longer than the limit is cut inside the word.
    return query or " ".join(words)[:MAX_QUERY_CHARS]


def search(query: str, limit: int = 5, backend: str | None = None) -> list[dict[str, str]]:
    chosen = resolve_search(backend)
    query = search_query(query)
    # A claim of only quote marks and dashes leaves nothing to search for,
    # and Brave and Tavily refuse an empty query with an HTTP error.
    if not query:
        return []
    call = {"tavily": _tavily, "brave": _brave}.get(chosen, _duckduckgo)
    try:
        return with_retries(lambda: call(query, limit))
    except NETWORK_ERRORS as exc:
        raise service_error(_SEARCH_NAMES[chosen], exc, _search_key_name(chosen)) from exc


def _search_key_name(backend: str) -> str | None:
    """The variable the backend's key was read from; DuckDuckGo needs none."""
    if backend == "tavily":
        return "TAVILY_API_KEY"
    if backend == "brave":
        return "BRAVE_API_KEY" if env_key("BRAVE_API_KEY") else "BRAVE_SEARCH_API_KEY"
    return None


def is_fetchable_url(url: str) -> bool:
    """True for http(s) URLs whose host is not localhost or a private,
    loopback, link-local or otherwise non-public IP address.

    IPv4 written short ("127.1") or as one number counts as an address, and
    an IPv6 address that carries an IPv4 one ([64:ff9b::7f00:1], [::127.0.0.1])
    is judged by the IPv4 address too.
    Host names are not resolved, so a public name that points at a private
    address is not caught here.
    """
    try:
        parsed = urllib.parse.urlsplit((url or "").strip())
        host = parsed.hostname
    except ValueError:
        return False
    if parsed.scheme.lower() not in {"http", "https"} or not host:
        return False
    host = host.lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not _SHORT_IPV4.fullmatch(host):
            return True  # a host name
        # The resolver reads "127.1", "2130706433" or "0x7f000001" as an
        # IPv4 address, so it must pass the same check as "127.0.0.1".
        try:
            address = ipaddress.IPv4Address(socket.inet_aton(host))
        except OSError:
            return False
    embedded = _embedded_ipv4(address)
    if embedded is not None and not (embedded.is_global and not embedded.is_multicast):
        return False
    return address.is_global and not address.is_multicast


# NAT64 addresses carry an IPv4 address in their last 32 bits, and a NAT64
# gateway connects to it: [64:ff9b::7f00:1] reaches 127.0.0.1.
_NAT64 = ipaddress.IPv6Network("64:ff9b::/96")
# IPv4-compatible addresses (::a.b.c.d) do the same on some stacks.
_IPV4_COMPATIBLE = ipaddress.IPv6Network("::/96")


def _embedded_ipv4(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> ipaddress.IPv4Address | None:
    """The IPv4 address inside a NAT64 or IPv4-compatible IPv6 address, else None."""
    if address.version == 6 and (address in _NAT64 or address in _IPV4_COMPATIBLE):
        return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
    return None


# IPv4 written with fewer than four parts, or with hex or octal parts.
_SHORT_IPV4 = re.compile(r"(?:0x[0-9a-f]*|\d+)(?:\.(?:0x[0-9a-f]*|\d+)){0,3}")


class _PublicOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to a URL that fetch_page would fetch itself."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_fetchable_url(newurl):
            raise urllib.error.URLError(f"redirect to a non-public address: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_page_opener = urllib.request.build_opener(_PublicOnlyRedirect)


# Query parameters that only say where a click came from. Two links that
# differ only in these point at the same page.
_TRACKING_PARAMS = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "igshid", "yclid"}


def _is_tracking_param(pair: str) -> bool:
    name = urllib.parse.unquote_plus(pair.split("=", 1)[0]).strip().lower()
    return name.startswith("utm_") or name in _TRACKING_PARAMS


def _path_part(part: str) -> str:
    """One part of a URL path with its percent escapes written one way.

    "Café", "Caf%C3%A9" and "Caf%c3%a9" are the same part, as are "~" and
    "%7E": the model often copies a link one way when the search gave it the
    other. "%2F" stays apart from "/", and bytes that are not UTF-8 are kept.
    """
    plain = urllib.parse.unquote(part, errors="surrogateescape")
    # Marks a path may hold as they are; the quote() call escapes the rest.
    return urllib.parse.quote(plain, "!$&'()*+,;=:@", None, "surrogateescape")


def normalize_url(url: str) -> str:
    """Key for spotting the same page twice: http and https, scheme and host
    case, a default port, the fragment, a trailing slash, percent escapes in
    the path and tracking parameters (utm_*, fbclid, gclid, ...) do not
    matter, nor does the order of differently named parameters; path and the
    other query parameters do."""
    try:
        parsed = urllib.parse.urlsplit(url.strip())
    except ValueError:
        # "http://[oops" is no URL urlsplit can read. Keyed as written, it
        # stays one result instead of ending the whole search.
        return url.strip()
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    # A port is the default only for its own scheme: http on 443 or https
    # on 80 is a different server. Strip it before http becomes https.
    default_port = {"http": ":80", "https": ":443"}.get(scheme)
    if default_port:
        netloc = netloc.removesuffix(default_port)
    if scheme == "http":
        scheme = "https"
    path = "/".join(map(_path_part, parsed.path.split("/"))).rstrip("/")
    pairs = [pair for pair in parsed.query.split("&") if pair and not _is_tracking_param(pair)]
    # Sorted by name only: a stable sort keeps repeated names (?tag=a&tag=b)
    # in their order, which a site may read as a different list.
    pairs.sort(key=lambda pair: urllib.parse.unquote_plus(pair.split("=", 1)[0]))
    query = "&".join(pairs)
    return urllib.parse.urlunsplit((scheme, netloc, path, query, ""))


def dedupe_results(results: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    """Drop empty and repeated URLs so each page-fetch slot goes to a
    different page. The first one wins, except that an https copy replaces
    an http one in its place."""
    seen: dict[str, int] = {}
    unique: list[dict[str, str]] = []
    for item in results:
        url = item.get("url") or ""
        # A URL of only spaces is no URL: kept, it took a page-fetch slot
        # that a real result could have had.
        if not url.strip():
            continue
        key = normalize_url(url)
        if key in seen:
            index = seen[key]
            kept = unique[index].get("url") or ""
            if kept.lower().startswith("http:") and url.lower().startswith("https:"):
                unique[index] = item
            continue
        if len(unique) >= limit:
            continue
        seen[key] = len(unique)
        unique.append(item)
    return unique


# Content types read as page text. A PDF, image or video decoded as text is
# noise to the model, and a video link can be gigabytes. A page with no
# Content-Type, or one that is empty or not a media type, is let through
# and read as HTML. Of two Content-Type headers the first counts.
_PAGE_TYPES = {"text/html", "text/plain", "application/xhtml+xml"}
# Only the start of a page goes to the model, so a long one is not read whole.
_PAGE_BYTES = 5_000_000


def _get(
    url: str, headers: dict[str, str] | None = None, opener=None, page: bool = False
) -> str:
    req = urllib.request.Request(
        url,
        headers=headers
        or {"User-Agent": "video-fact-check/1.0 (research; +https://github.com)"},
    )
    open_url = opener.open if opener is not None else urllib.request.urlopen
    plain = False
    with open_url(req, timeout=30) as resp:
        if page:
            content_type = resp.headers.get_content_type()
            if content_type not in _PAGE_TYPES:
                raise ValueError(f"not a web page: {content_type}")
            raw = resp.read(_PAGE_BYTES)
            # Sent as text/plain, a page is shown by a browser as written, so
            # it is not read as HTML. Read so, an RFC's "<http://...>" or a
            # "len<max" took the words after it for a tag and dropped them,
            # and an unclosed "<style" in a code sample hid the rest of the
            # page. get_content_type() says text/plain for a missing, empty
            # or broken header too, so the header itself is read here.
            plain = _media_type(resp.headers.get("Content-Type")) == "text/plain"
        else:
            raw = resp.read()
        if page and (marked := _bom_charset(raw)):
            bom, charset = marked
            text = raw[len(bom) :].decode(charset, errors="replace")
        else:
            charset = resp.headers.get_content_charset()
            if plain and not charset and not _starts_as_html(raw.decode("latin-1")):
                text = _utf8_or_cp1252(raw)
            else:
                if page and not charset:
                    charset = _meta_charset(raw)
                text = raw.decode(_known_charset(charset), errors="replace")
    if not page:
        return text
    # HTML sent as text/plain, as raw.githubusercontent.com sends it, is
    # read as HTML: as written, its markup reached the model and no quote
    # of its text passed the verbatim check.
    if plain and not _starts_as_html(text):
        return " ".join(text.split())
    return html_to_text(text)


def _media_type(header) -> str:
    """The media type a Content-Type header names, lowercased, or ""."""
    return str(header or "").split(";", 1)[0].strip().lower()


_SPACE = " \t\r\n\f"
# A tag only an HTML page starts with, its name followed by a space, ">"
# or "/", so "<htmlish>" or "<header>" in plain text does not count.
_HTML_TAG = re.compile(
    rf"<(?:!doctype[{_SPACE}]+html|html|head|body|meta|title)(?=[{_SPACE}/>])",
    re.IGNORECASE,
)


def _starts_as_html(text: str) -> bool:
    """Whether text starts as an HTML page does: after spaces, <!--
    comments --> and an <?xml ...?> prolog, with <!doctype html>, <html>,
    <head>, <body>, <meta> or <title>. Prose such as "Use <html> to start
    a page." does not."""
    at = 0
    while True:
        while at < len(text) and text[at] in _SPACE:
            at += 1
        if text.startswith("<!--", at):
            close = "-->"
        elif text.startswith("<?", at):
            close = ">"
        else:
            return bool(_HTML_TAG.match(text, at))
        end = text.find(close, at + 2)
        if end < 0:
            return False
        at = end + len(close)


# One whole UTF-8 character of two to four bytes, see _utf8_or_cp1252.
_UTF8_MULTIBYTE = re.compile(
    rb"[\xc2-\xdf][\x80-\xbf]|\xe0[\xa0-\xbf][\x80-\xbf]"
    rb"|[\xe1-\xec\xee\xef][\x80-\xbf]{2}|\xed[\x80-\x9f][\x80-\xbf]"
    rb"|\xf0[\x90-\xbf][\x80-\xbf]{2}|[\xf1-\xf3][\x80-\xbf]{3}|\xf4[\x80-\x8f][\x80-\xbf]{2}"
)
# The bytes below 0x80, deleted to count the bad bytes left.
_ASCII = bytes(range(0x80))


def _utf8_or_cp1252(raw: bytes) -> str:
    """A text/plain page that names no charset, read as browsers read one:
    as UTF-8, or as Windows-1252 when it has more non-ASCII bytes outside
    UTF-8 characters than UTF-8 characters of two to four bytes. Read as
    UTF-8 only, "Café" in Latin-1 got a U+FFFD mark and no quote with an
    accent passed the verbatim check. Reading UTF-8 as Windows-1252 breaks
    one character for each UTF-8 character, and reading Windows-1252 as
    UTF-8 about one for each bad byte, so the page is read the way that
    breaks fewer. A UTF-8 page with one stray bad byte stays UTF-8, with a
    U+FFFD mark for that byte only, and a Windows-1252 page whose "é\xa0»"
    or "É”" happens to form one UTF-8 character is still Windows-1252. A
    character cut in half at _PAGE_BYTES is dropped."""
    body = raw
    if len(raw) >= _PAGE_BYTES:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        decoder.decode(raw[-3:])
        body = raw[: len(raw) - len(decoder.getstate()[0])]
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        rest, good = _UTF8_MULTIBYTE.subn(b"", body)
        bad = len(rest.translate(None, _ASCII))
        if bad <= good:
            return body.decode("utf-8", errors="replace")
        return raw.decode("cp1252", errors="replace")


# Byte order marks and the encoding each one names, the ones browsers know.
_BOMS = (
    (codecs.BOM_UTF8, "utf-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)


def _bom_charset(raw: bytes) -> tuple[bytes, str] | None:
    """The byte order mark a page starts with and its encoding, or None.

    Browsers read a page by its mark before any charset in the header or a
    <meta> tag. A UTF-8 page sent with "charset=ISO-8859-1" was read as
    Windows-1252, so "Café" became "CafÃ©" and the text began with "ï»¿",
    and a UTF-16 page came out as one letter and a NUL at a time. No quote
    with an accent, or from a UTF-16 page, passed the verbatim check.
    """
    for bom, charset in _BOMS:
        if raw.startswith(bom):
            return bom, charset
    return None


# <meta charset="..."> or <meta http-equiv="Content-Type" content="...;
# charset=...">, which browsers look for in the first 1024 bytes.
_META_CHARSET = re.compile(
    rb"<meta[^>]*?charset\s*=\s*[\"']?\s*([A-Za-z0-9._:-]+)", re.IGNORECASE
)


def _meta_charset(raw: bytes) -> str | None:
    """The charset a page names in its own <meta> tag, for a server that sends none.

    Many German, French and Japanese sites send Windows-1252, Latin-1 or
    Shift_JIS this way. Read as UTF-8, every accented letter or kana became
    a replacement mark, and no quote with one in it passed the verbatim check.
    A <meta> naming UTF-16 or UTF-32 is read as UTF-8, as browsers do: the
    tag itself could only be found because the bytes are not UTF-16.
    """
    match = _META_CHARSET.search(raw[:1024])
    if not match:
        return None
    charset = match.group(1).decode("ascii").lower()
    return "utf-8" if charset.startswith(("utf-16", "utf-32")) else charset


# Codecs Python counts as text encodings that no web page is written in.
# They decode without raising, so the check below does not catch them:
# "punycode" reads ASCII as empty text, the escape codecs read Python
# string escapes.
_PYTHON_CODECS = {"punycode", "unicode-escape", "raw-unicode-escape"}


def _known_charset(charset: str | None) -> str:
    """charset when Python can decode it, else UTF-8.

    A misspelled or made-up name made decode() raise LookupError, and the
    page was dropped as if it could not be fetched. Latin-1 and ASCII are
    read as Windows-1252, as browsers do: pages labelled so use its curly
    quotes and dashes, which Latin-1 reads as control characters. A codec
    that is not a text encoding, such as "base64" or "hex", or one that cannot
    decode a page, such as "undefined", counts as unknown, as does a
    Python-only codec such as "punycode", which reads a page as empty text.
    """
    try:
        info = codecs.lookup(charset or "utf-8")
    except LookupError:
        return "utf-8"
    if not getattr(info, "_is_text_encoding", True) or info.name in _PYTHON_CODECS:
        return "utf-8"
    # "undefined" always raises, and "idna" does with errors="replace".
    try:
        b"\xff".decode(info.name, errors="replace")
    except (UnicodeError, LookupError):
        return "utf-8"
    name = info.name
    return "cp1252" if name in {"iso8859-1", "ascii"} else name


def _post_json(url: str, payload: dict, headers: dict[str, str]) -> dict:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _reply_object(body, backend: str) -> dict:
    """body when it is a JSON object. A list, string or null reply ended the
    run with a Python traceback; it now ends it with one line, as a reply
    that is not JSON does."""
    if not isinstance(body, dict):
        raise ServiceError(
            f"The {_SEARCH_NAMES[backend]} request failed: the reply was not a JSON object"
        )
    return body


def _result_items(items) -> list[dict]:
    """The results in a reply's list that are objects. A null or other value
    in the list is skipped instead of ending the run."""
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _tavily(query: str, limit: int) -> list[dict[str, str]]:
    body = _post_json(
        "https://api.tavily.com/search",
        {"api_key": env_key("TAVILY_API_KEY"), "query": query, "max_results": limit},
        {"Content-Type": "application/json"},
    )
    body = _reply_object(body, "tavily")
    results = []
    for item in _result_items(body.get("results")):
        results.append(
            {
                "url": _text(item.get("url")),
                "title": _text(item.get("title")),
                "snippet": _text(item.get("content")),
            }
        )
    return dedupe_results(results, limit)


def _brave(query: str, limit: int) -> list[dict[str, str]]:
    key = env_key("BRAVE_API_KEY") or env_key("BRAVE_SEARCH_API_KEY")
    url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
        {"q": query, "count": str(limit)}
    )
    raw = _get(url, {"Accept": "application/json", "X-Subscription-Token": key or ""})
    body = _reply_object(json.loads(raw), "brave")
    # A "web" part that is not an object holds no results, as one without
    # a results list does.
    web = body.get("web")
    results = []
    for item in _result_items(web.get("results") if isinstance(web, dict) else None):
        results.append(
            {
                "url": _text(item.get("url")),
                "title": _markup_text(item.get("title")),
                "snippet": _markup_text(item.get("description")),
            }
        )
    return dedupe_results(results, limit)


_DDG_LINK = re.compile(
    r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_DDG_SNIP = re.compile(
    r'class="result__snippet"[^>]*>(.*?)</(?:a|td|div)>',
    re.IGNORECASE | re.DOTALL,
)


def _markup_text(value) -> str:
    """Text of a search result's HTML title or snippet.

    DuckDuckGo and Brave send these as HTML: "AT&amp;T&#x27;s" with the
    query words in <b> or <strong>. Kept as they came, the reports showed
    the entities and tags as written, and "<b>Apollo</b>&#x27;s" became
    "Apollo 's". Tavily sends plain text and does not come through here.
    """
    return html_to_text(value, hide=False) if isinstance(value, str) else ""


def parse_duckduckgo_html(html: str, limit: int = 5) -> list[dict[str, str]]:
    results = []
    snippets = [_markup_text(snip) for snip in _DDG_SNIP.findall(html)]
    for index, match in enumerate(_DDG_LINK.finditer(html)):
        href = match.group(1)
        title = _markup_text(match.group(2))
        url = _unwrap_ddg(href)
        if url is None or not url.startswith("http"):
            continue
        snippet = snippets[index] if index < len(snippets) else ""
        results.append({"url": url, "title": title, "snippet": snippet})
    return dedupe_results(results, limit)


def _is_ddg_host(netloc: str) -> bool:
    host = netloc.lower().rsplit("@", 1)[-1].split(":", 1)[0]
    return host == "duckduckgo.com" or host.endswith(".duckduckgo.com")


def _unwrap_ddg(href: str) -> str | None:
    """The real result URL, or None for DuckDuckGo's own links.

    Ads (``/y.js``) are dropped. Other DuckDuckGo redirects are unwrapped when
    their ``uddg`` parameter holds a real http(s) URL, and dropped otherwise.
    """
    href = html_unescape(href.strip())
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if not _is_ddg_host(parsed.netloc):
        return href
    if parsed.path.startswith("/y.js"):
        return None
    target = (urllib.parse.parse_qs(parsed.query).get("uddg") or [""])[0].strip()
    target_parsed = urllib.parse.urlparse(target)
    if target_parsed.scheme in {"http", "https"} and target_parsed.netloc and not _is_ddg_host(
        target_parsed.netloc
    ):
        return target
    return None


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
    if not is_fetchable_url(url):
        raise ValueError(f"not a public http(s) URL: {url}")
    # The page's visible text: read as HTML, unless it was sent as plain text.
    return _get(url, opener=_page_opener, page=True)

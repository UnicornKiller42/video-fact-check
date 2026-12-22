from email.message import Message

import vfc.search as search_mod


class FakeResponse:
    def __init__(self, body: bytes, content_type: str):
        self.body = body
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def read(self, amount=None):
        return self.body if amount is None else self.body[:amount]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, response):
        self.response = response

    def open(self, req, timeout=None):
        return self.response


def _fetch(monkeypatch, body: bytes, content_type: str = "text/html") -> str:
    monkeypatch.setattr(search_mod, "_page_opener", FakeOpener(FakeResponse(body, content_type)))
    return search_mod.fetch_page("https://example.com/page")


def test_meta_charset_is_used_when_the_header_names_none(monkeypatch):
    html = '<html><head><meta charset="windows-1252"></head><p>Müller sagte „Größe“</p>'
    text = _fetch(monkeypatch, html.encode("windows-1252"))
    assert "Müller sagte „Größe“" in text


def test_http_equiv_charset_is_used(monkeypatch):
    html = (
        '<meta http-equiv="Content-Type" content="text/html; charset=Shift_JIS">'
        "<p>東京は日本の首都です。</p>"
    )
    assert "東京は日本の首都です。" in _fetch(monkeypatch, html.encode("shift_jis"))


def test_header_charset_wins_over_meta(monkeypatch):
    html = '<meta charset="shift_jis"><p>Café</p>'
    text = _fetch(monkeypatch, html.encode("utf-8"), "text/html; charset=utf-8")
    assert "Café" in text


def test_unknown_charset_is_read_as_utf8_instead_of_dropping_the_page(monkeypatch):
    text = _fetch(monkeypatch, "<p>Café</p>".encode("utf-8"), "text/html; charset=x-no-such")
    assert text == "Café"


def test_page_without_any_charset_is_utf8(monkeypatch):
    assert _fetch(monkeypatch, "<p>Café</p>".encode("utf-8")) == "Café"


def test_latin1_label_reads_curly_quotes_as_browsers_do(monkeypatch):
    html = "<p>He said “no” – twice</p>"
    text = _fetch(monkeypatch, html.encode("cp1252"), "text/html; charset=ISO-8859-1")
    assert text == "He said “no” – twice"


def test_utf16_in_meta_is_read_as_utf8(monkeypatch):
    html = '<meta charset="utf-16"><p>Café</p>'
    assert "Café" in _fetch(monkeypatch, html.encode("utf-8"))


def test_charset_naming_a_non_text_codec_is_read_as_utf8(monkeypatch):
    # "base64" or "hex" are Python codecs, but not text encodings: decode()
    # raised LookupError and the page was dropped as if it could not be fetched.
    for label in ("base64", "hex", "rot13"):
        text = _fetch(monkeypatch, "<p>Café</p>".encode("utf-8"), f"text/html; charset={label}")
        assert text == "Café"
    html = '<meta charset="zlib"><p>Café</p>'
    assert "Café" in _fetch(monkeypatch, html.encode("utf-8"))

from test_page_charset import FakeOpener, FakeResponse

import vfc.search as search_mod


def _fetch(monkeypatch, body: bytes, content_type: str) -> str:
    monkeypatch.setattr(search_mod, "_page_opener", FakeOpener(FakeResponse(body, content_type)))
    return search_mod.fetch_page("https://example.com/page")


def test_utf8_mark_wins_over_a_latin1_header(monkeypatch):
    body = "﻿<p>Café opened in 1950</p>".encode("utf-8")
    text = _fetch(monkeypatch, body, "text/html; charset=ISO-8859-1")
    assert text == "Café opened in 1950"


def test_utf8_mark_wins_over_a_meta_charset(monkeypatch):
    body = '﻿<meta charset="iso-8859-1"><p>Müller sagte „Größe“</p>'.encode("utf-8")
    assert _fetch(monkeypatch, body, "text/html") == "Müller sagte „Größe“"


def test_utf8_mark_without_any_charset_is_dropped(monkeypatch):
    body = "﻿Café opened in 1950".encode("utf-8")
    assert _fetch(monkeypatch, body, "text/plain") == "Café opened in 1950"


def test_utf16_pages_with_a_mark_are_read(monkeypatch):
    for codec in ("utf-16-le", "utf-16-be"):
        body = "﻿<p>東京は日本の首都です。Café</p>".encode(codec)
        assert _fetch(monkeypatch, body, "text/html") == "東京は日本の首都です。Café"


def test_page_without_a_mark_still_follows_its_header(monkeypatch):
    body = "<p>Café</p>".encode("windows-1252")
    assert _fetch(monkeypatch, body, "text/html; charset=windows-1252") == "Café"

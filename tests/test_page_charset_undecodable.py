"""A charset Python knows but cannot decode a page with counts as unknown.

"undefined" is a real Python codec whose decode() always raises, and
servers that fill the header from an unset variable send
"charset=undefined". "idna" raises with errors="replace". Either way the
page was dropped as if it could not be fetched, instead of read as UTF-8.
"""

import pytest

from test_page_charset import _fetch


@pytest.mark.parametrize("label", ["undefined", "idna"])
def test_header_charset_that_cannot_decode_is_read_as_utf8(monkeypatch, label):
    text = _fetch(monkeypatch, "<p>Café</p>".encode("utf-8"), f"text/html; charset={label}")
    assert text == "Café"


def test_meta_charset_that_cannot_decode_is_read_as_utf8(monkeypatch):
    html = '<meta charset="undefined"><p>Café</p>'
    assert "Café" in _fetch(monkeypatch, html.encode("utf-8"))

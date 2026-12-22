"""A charset naming a Python-only codec is read as UTF-8.

"punycode" is a text codec to Python, so it passed the text-encoding check,
and it decodes any ASCII page to empty text without raising, so the page's
text was lost. "unicode-escape" and "raw-unicode-escape" read bytes as
Python string escapes, not as a page's letters. None of them is a charset a
web page can be written in.
"""

import pytest

from test_page_charset import _fetch


@pytest.mark.parametrize(
    "label", ["punycode", "unicode-escape", "raw_unicode_escape"]
)
def test_python_only_codec_in_header_is_read_as_utf8(monkeypatch, label):
    text = _fetch(monkeypatch, "<p>Café</p>".encode("utf-8"), f"text/html; charset={label}")
    assert text == "Café"


def test_python_only_codec_in_meta_is_read_as_utf8(monkeypatch):
    html = '<meta charset="punycode"><p>Café</p>'
    assert "Café" in _fetch(monkeypatch, html.encode("utf-8"))

"""A page sent as text/plain is read as written, as a browser shows it.

Read as HTML, an RFC's "<http://...>" or a "len<max" was taken for a tag,
so the words after it never reached the model and no quote of them passed
the verbatim check, and an unclosed "<style" hid the rest of the page.
"""

import pytest
from test_page_content_type import FakeOpener, FakeResponse

import vfc.search as search_mod
from vfc.quotes import quote_in_page


def _fetch(monkeypatch, body: str, content_type) -> str:
    response = FakeResponse(body.encode("utf-8"), content_type)
    monkeypatch.setattr(search_mod, "_page_opener", FakeOpener(response))
    return search_mod.fetch_page("https://example.com/rfc9110.txt")


def test_angle_brackets_in_plain_text_keep_their_words(monkeypatch):
    body = "A request is valid if len<max and\n   names <http://www.w3.org/>. Limit: 8000."
    text = _fetch(monkeypatch, body, "text/plain; charset=utf-8")
    assert text == "A request is valid if len<max and names <http://www.w3.org/>. Limit: 8000."
    assert quote_in_page("valid if len<max and names", text)


def test_an_unclosed_style_tag_does_not_hide_the_rest(monkeypatch):
    body = "Write <style in the head.\n\nApollo 11 landed on 20 July 1969."
    assert "Apollo 11 landed on 20 July 1969." in _fetch(monkeypatch, body, "text/plain")


def test_entities_in_plain_text_stay_as_written(monkeypatch):
    body = "Costs &para 4 and AT&amp;T rose."
    assert _fetch(monkeypatch, body, "text/plain") == "Costs &para 4 and AT&amp;T rose."


@pytest.mark.parametrize("content_type", ["text/html", None])
def test_html_and_pages_without_a_type_are_still_read_as_html(monkeypatch, content_type):
    body = "<p>Twelve people</p><style>p{}</style><p>walked on the Moon &amp; back.</p>"
    text = _fetch(monkeypatch, body, content_type)
    assert text == "Twelve people walked on the Moon & back."


def _fetch_bytes(monkeypatch, body: bytes, headers) -> str:
    response = FakeResponse(body, None)
    for name, value in headers:
        response.headers[name] = value
    monkeypatch.setattr(search_mod, "_page_opener", FakeOpener(response))
    return search_mod.fetch_page("https://example.com/page")


HTML = (
    "<!DOCTYPE html><html><head><title>T</title><style>p{}</style>"
    "<script>var a = 1</script></head><body><p>Twelve people &amp; more</p></body></html>"
)


@pytest.mark.parametrize(
    "body",
    [
        HTML,
        "\n  " + HTML,
        "<html lang=en><body><p>Twelve people &amp; more</p></body></html>",
        "﻿<HTML><p>Twelve people &amp; more</p></HTML>",
        "<!doctype   HTML>\n<p>Twelve people &amp; more</p>",
        "<!-- MIT license -->\n" + HTML,
        "<!-- one -->  <!---->\n<!-- two\n -->" + HTML,
        '<?xml version="1.0" encoding="utf-8"?>\n' + HTML,
        "<head><title>T</title></head><body><p>Twelve people &amp; more</p></body>",
        "<BODY>\n<p>Twelve people &amp; more</p>",
        '<meta charset="utf-8"><p>Twelve people &amp; more</p>',
        "<title>T</title><p>Twelve people &amp; more</p>",
        "<body/><p>Twelve people &amp; more</p>",
    ],
)
@pytest.mark.parametrize("content_type", ["text/plain", "text/plain; charset=utf-8"])
def test_html_sent_as_plain_text_is_read_as_html(monkeypatch, body, content_type):
    # raw.githubusercontent.com sends an .html file as text/plain.
    text = _fetch(monkeypatch, body, content_type)
    assert text.endswith("Twelve people & more")
    assert "<" not in text and "var a" not in text
    assert quote_in_page("Twelve people & more", text)


def test_html_sent_as_plain_text_finds_its_meta_charset(monkeypatch):
    body = b'<!doctype html><meta charset="iso-8859-1"><p>Caf\xe9 \x93open\x94</p>'
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == "Café “open”"


def test_a_header_charset_still_wins_over_the_meta_charset(monkeypatch):
    body = '<html><meta charset="iso-8859-1"><p>Café</p></html>'.encode("utf-8")
    headers = [("Content-Type", "text/plain; charset=utf-8")]
    assert _fetch_bytes(monkeypatch, body, headers) == "Café"


@pytest.mark.parametrize(
    "body",
    [
        "<htmlish> is a word, len<max",
        "Use <html> to start a page.",
        "<!doctype xml>",
        "<header> and <bodyguard> are words",
        "<!-- a comment that never ends <html>",
        "<?php echo 1 <html>",
        "<!-- note --> Use <html> to start a page.",
        "<html",
    ],
)
def test_only_a_page_that_starts_as_html_counts(monkeypatch, body):
    assert _fetch(monkeypatch, body, "text/plain") == body


@pytest.mark.parametrize("content_type", ["", "html", "text", ";charset=utf-8", "text/plain/x"])
def test_an_empty_or_broken_content_type_is_read_as_html(monkeypatch, content_type):
    body = b"<p>Twelve people</p><style>p{}</style><p>walked &amp; back.</p>"
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", content_type)])
    assert text == "Twelve people walked & back."


@pytest.mark.parametrize(
    "content_type", ["TEXT/PLAIN", "text/plain ; charset=utf-8", " Text/Plain;x=1"]
)
def test_text_plain_in_any_case_or_spacing_is_plain(monkeypatch, content_type):
    text = _fetch_bytes(monkeypatch, b"a<b>c</b> d", [("content-type", content_type)])
    assert text == "a<b>c</b> d"


@pytest.mark.parametrize(
    "headers, expected",
    [
        ([("Content-Type", "text/html"), ("Content-Type", "text/plain")], "ac d"),
        ([("Content-Type", "text/plain"), ("Content-Type", "text/html")], "a<b>c</b> d"),
    ],
)
def test_of_two_content_types_the_first_counts(monkeypatch, headers, expected):
    # As before this change: the first header decides the type, the charset
    # and now whether the page is plain text, so they never disagree.
    assert _fetch_bytes(monkeypatch, b"a<b>c</b> d", headers) == expected


@pytest.mark.parametrize(
    "body, expected",
    [
        ("the well-\nknown port", "the well- known port"),
        ("send an e-\nmail", "send an e- mail"),
        ("see https://example.org/long-\npath/x", "see https://example.org/long- path/x"),
        ("Wind power is sus-\r\n   tainable.", "Wind power is sus- tainable."),
        ("x = a-\n  b", "x = a- b"),
    ],
)
def test_a_hyphen_at_a_line_end_is_kept_as_written(monkeypatch, body, expected):
    # Only spaces are collapsed, as on the HTML path: joining "well-" and
    # "known" into "wellknown", or a URL or code into one word, was wrong.
    assert _fetch(monkeypatch, body, "text/plain") == expected


def test_plain_text_that_is_not_utf8_is_read_as_windows_1252(monkeypatch):
    body = "Café “open” – €5".encode("cp1252")
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == "Café “open” – €5"
    assert "�" not in text


@pytest.mark.parametrize("body", [b"Caf\xe9", b"na\xefve \xe0", b"\xc3"])
def test_a_1252_letter_at_the_end_is_not_taken_for_a_cut_one(monkeypatch, body):
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == body.decode("cp1252")


def test_plain_text_in_utf8_stays_utf8(monkeypatch):
    body = "Café – 日本".encode("utf-8")
    assert _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")]) == body.decode()


def test_a_utf8_letter_cut_at_the_byte_limit_does_not_switch_to_1252(monkeypatch):
    monkeypatch.setattr(search_mod, "_PAGE_BYTES", 7)
    body = "Café été".encode("utf-8")  # the limit cuts the second é
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == "Café"


@pytest.mark.parametrize(
    "body, expected",
    [
        ("Café".encode("utf-8"), "Café"),  # ends on a whole character
        (b"Caf\xc3\xa9 \xe2\x82", "Café"),  # the euro sign is cut
        ("“Café” – ok".encode("cp1252"), "“Café” – ok"),  # no UTF-8 character in it
    ],
)
def test_a_body_of_exactly_the_byte_limit(monkeypatch, body, expected):
    monkeypatch.setattr(search_mod, "_PAGE_BYTES", len(body))
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == expected


def test_one_stray_byte_in_a_utf8_page_does_not_garble_its_accents(monkeypatch):
    body = "Café über naïve ".encode("utf-8") * 3 + b"\xa0end"
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == "Café über naïve " * 3 + "\ufffdend"
    assert quote_in_page("Café über naïve", text)


def test_a_plain_charset_in_the_header_is_used_as_before(monkeypatch):
    body = "Café".encode("latin-1")
    headers = [("Content-Type", "text/plain; charset=iso-8859-1")]
    assert _fetch_bytes(monkeypatch, body, headers) == "Café"


@pytest.mark.parametrize(
    "words",
    [
        "Le café\xa0» est ouvert. À bientôt, garçon.",  # "é\xa0»" is one UTF-8 character
        "CAFÉ” said the sign; déjà vu",  # so is "É”"
        "Ã© is mojibake for é in this FAQ; naïve, café",
    ],
)
def test_a_1252_page_with_one_utf8_looking_character_stays_1252(monkeypatch, words):
    # Before, one whole UTF-8 character anywhere made the page UTF-8, and
    # every other accent became a U+FFFD mark.
    body = words.encode("cp1252")
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == " ".join(words.split())
    assert "\ufffd" not in text


@pytest.mark.parametrize(
    "body, expected",
    [
        # As many UTF-8 characters as bad bytes: UTF-8.
        ("é ".encode("utf-8") + b"\xa0", "é �"),
        ("é ü ".encode("utf-8") + b"\xa0 \x92", "é ü � �"),
        # Fewer: Windows-1252.
        ("é ".encode("utf-8") + b"\xa0 \x92", "Ã© \xa0 ’"),
    ],
)
def test_utf8_needs_a_character_for_each_bad_byte(monkeypatch, body, expected):
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == " ".join(expected.split())


@pytest.mark.parametrize(
    "body, expected",
    [
        (
            "He said “the moon is cheese” and left. It’s".encode() + b" Bob\x92s fault.",
            "He said “the moon is cheese” and left. It’s Bob�s fault.",
        ),
        ("Café über".encode() + b" \x92", "Café über �"),
        ("😀 ok".encode() + b" caf\xe9", "😀 ok caf�"),
    ],
)
def test_a_short_utf8_page_with_one_stray_byte_stays_utf8(monkeypatch, body, expected):
    # With four UTF-8 characters needed per bad byte, these were read as
    # Windows-1252 and every curly quote, accent and emoji was garbled.
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == expected


def test_a_character_cut_at_the_limit_is_not_counted_as_a_bad_byte(monkeypatch):
    body = "Café über naïve à ".encode("utf-8") + b"\xa0" + "é".encode("utf-8")[:1]
    monkeypatch.setattr(search_mod, "_PAGE_BYTES", len(body))
    text = _fetch_bytes(monkeypatch, body, [("Content-Type", "text/plain")])
    assert text == "Café über naïve à �"

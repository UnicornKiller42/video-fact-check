"""A quote from a page in Chinese, Japanese or Thai is found mid-sentence.

These scripts put no spaces between words, so every letter is a word edge,
and a verbatim quote that starts or ends between two letters is still whole.
"""

import pytest

from vfc.quotes import filter_quotes, quote_in_page


@pytest.mark.parametrize(
    "quote, page",
    [
        ("人口超过一千三百万", "据报道，东京的人口超过一千三百万人。"),
        ("東京の人口は", "東京の人口は千四百万人です。"),
        ("ประชากร", "กรุงเทพมีประชากรมาก"),
    ],
)
def test_quote_inside_an_unspaced_sentence_is_found(quote, page):
    assert quote_in_page(quote, page)


def test_unspaced_quote_survives_the_filter():
    pages = {"https://a.example/": "据报道，东京的人口超过一千三百万人。"}
    evidence = [{"url": "https://a.example/", "quote": "东京的人口超过一千三百万"}]
    assert filter_quotes(evidence, pages) == evidence


def test_latin_quote_still_cannot_start_inside_a_word():
    assert not quote_in_page("erlin is big", "Berlin is big.")
    assert not quote_in_page("Berlin is bi", "Berlin is big.")


def test_unspaced_quote_not_on_the_page_is_still_dropped():
    assert not quote_in_page("人口超过两千万", "据报道，东京的人口超过一千三百万人。")

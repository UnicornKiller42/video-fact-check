"""A quote in an unspaced script still cannot cut a number in two.

Chinese, Japanese and Thai put no spaces between words, but a number is one
word: "一千三" quoted from "一千三百万" reads 1,300 where the page says 13
million, and Thai digits are digits like any others.
"""

import pytest

from vfc.quotes import quote_in_page


@pytest.mark.parametrize(
    "quote, page",
    [
        ("人口超过一千三", "东京的人口超过一千三百万人。"),
        ("三百万", "人口超过一千三百万人。"),
        ("ประชากร ๑๒", "ประชากร ๑๒๓ ล้านคน"),
        ("๒๓ ล้าน", "ประชากร ๑๒๓ ล้านคน"),
    ],
)
def test_quote_that_cuts_a_number_is_dropped(quote, page):
    assert not quote_in_page(quote, page)


@pytest.mark.parametrize(
    "quote, page",
    [
        ("人口超过一千三百万", "东京的人口超过一千三百万人。"),
        ("一千三百万人", "东京的人口超过一千三百万人。"),
        ("ประชากร ๑๒๓", "ประชากร ๑๒๓ ล้านคน"),
    ],
)
def test_quote_that_ends_after_a_whole_number_is_kept(quote, page):
    assert quote_in_page(quote, page)

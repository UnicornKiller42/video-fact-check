from vfc.quotes import quote_in_page
from vfc.search import html_to_text


def test_inline_tags_do_not_split_words_or_punctuation():
    page = (
        "<p>It is <a href='/wiki/Berlin'>Berlin</a>, the capital. "
        "<b>Ber</b>lin has 3.8 million people, the 1<sup>st</sup> in "
        "<em>Germany</em>.</p>"
    )
    text = html_to_text(page)
    assert "Berlin, the capital." in text
    assert "Berlin has 3.8 million people, the 1st in Germany." in text
    assert quote_in_page("It is Berlin, the capital.", text)


def test_block_tags_and_line_breaks_still_separate_words():
    page = "<h1>Title</h1><p>One</p><p>two<br>three</p><ul><li>a</li><li>b</li></ul>"
    assert html_to_text(page) == "Title One two three a b"


def test_scripts_and_styles_are_dropped_without_joining_words():
    page = "<p>left<script>var x = 1;</script>right</p><style>p{}</style><p>next</p>"
    assert html_to_text(page) == "leftright next"


def test_whitespace_is_folded():
    assert html_to_text("<p>  a \n\n b\t</p>\n<p> c </p>") == "a b c"

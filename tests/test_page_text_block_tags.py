import pytest

from vfc.quotes import quote_in_page
from vfc.search import html_to_text

# Tags a browser shows as their own block (the HTML standard's rendering
# section), so the text either side of them is never one word.
BLOCK = [
    "center", "dialog", "dir", "fieldset", "hgroup", "legend", "listing",
    "menu", "optgroup", "search", "xmp",
]


@pytest.mark.parametrize("tag", BLOCK)
def test_block_tag_separates_words(tag):
    # A <dialog> is shown only when open.
    opened = " open" if tag == "dialog" else ""
    page = f"<div>end<{tag}{opened}>Start</{tag}>next</div>"
    assert html_to_text(page) == "end Start next"


def test_quote_after_a_legend_is_found():
    page = (
        "<form><fieldset><legend>Results</legend>The vote passed 52 to 48."
        "</fieldset></form>"
    )
    assert quote_in_page("The vote passed 52 to 48.", html_to_text(page))
    assert "ResultsThe" not in html_to_text(page)


@pytest.mark.parametrize(
    "tag", ["span", "a", "b", "i", "em", "strong", "sup", "sub", "small", "mark", "abbr", "code"]
)
def test_inline_tag_still_joins_words(tag):
    assert html_to_text(f"<p>Ber<{tag}>lin</{tag}>er</p>") == "Berliner"

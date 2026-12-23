"""Text a visitor never sees is left out of a page's text.

A browser does not show an element with the hidden attribute, a <dialog>
that is not open, the inside of a <template>, or an element whose inline
style says display: none or visibility: hidden. Their text must not reach
the model or pass the verbatim quote check.
"""

import time

import pytest

from vfc.quotes import quote_in_page
from vfc.search import html_to_text

HIDDEN = [
    "<div hidden>The vote failed 10 to 90.</div>",
    "<p hidden=''>The vote failed 10 to 90.</p>",
    "<section HIDDEN>The vote failed 10 to 90.</section>",
    "<dialog>The vote failed 10 to 90.</dialog>",
    "<template><p>The vote failed 10 to 90.</p></template>",
    "<div style='display:none'>The vote failed 10 to 90.</div>",
    "<div style='color: red; Display: None !important'>The vote failed 10 to 90.</div>",
    "<span style='visibility:hidden'>The vote failed 10 to 90.</span>",
]


@pytest.mark.parametrize("hidden", HIDDEN)
def test_hidden_text_is_dropped(hidden):
    page = f"<body><p>The vote passed 52 to 48.</p>{hidden}<p>Turnout was high.</p></body>"
    text = html_to_text(page)
    assert text == "The vote passed 52 to 48. Turnout was high."
    assert not quote_in_page("The vote failed 10 to 90.", text)


def test_nested_tags_inside_a_hidden_element_stay_hidden():
    page = (
        "<div hidden><div><p>secret <b>one</b></p><div>secret two</div></div>"
        "<img src='x'><br>secret three</div><p>shown</p>"
    )
    assert html_to_text(page) == "shown"


def test_hidden_inline_element_does_not_split_a_word():
    assert html_to_text("<p>Ber<span hidden>xx</span>lin</p>") == "Berlin"


def test_unclosed_hidden_element_ends_with_its_parent_or_sibling():
    assert html_to_text("<div><p hidden>secret</div>shown") == "shown"
    assert html_to_text("<ul><li hidden>secret<li>shown</ul>") == "shown"
    assert html_to_text("<p hidden>secret<div>shown</div>") == "shown"


def test_hidden_void_tag_hides_nothing_after_it():
    assert html_to_text("<p><input hidden><img hidden src=x>shown</p><br hidden/>too") == (
        "shown too"
    )
    assert html_to_text("<div hidden>a</br>secret</div>shown") == "shown"


def test_visible_elements_are_kept():
    page = (
        "<dialog open>one</dialog><div hidden='until-found'>two</div>"
        "<div style='display:block'>three</div><div aria-hidden='true'>four</div>"
        "<details><summary>five</summary>six</details>"
    )
    assert html_to_text(page) == "one two three four five six"


@pytest.mark.parametrize(
    "page",
    [
        # A new item, term or cell ends a hidden one with all left open in it.
        "<ul><li hidden><p>secret<li>The vote passed.</ul>",
        "<ul><li hidden><div>secret <span>more<li>The vote passed.</ul>",
        "<dl><dt hidden>secret<dd>The vote passed.</dl>",
        "<dl><dd hidden>secret<dt>The vote passed.</dl>",
        "<table><tr><th hidden>secret<td>The vote passed.</table>",
        "<table><tr><td hidden>secret<tr><td>The vote passed.</table>",
        "<table><tr hidden><td>a<td>b<tr><td>The vote passed.</table>",
        "<table><thead><tr hidden><th>a<tbody><tr><td>The vote passed.</table>",
        "<select><optgroup hidden label=a><option>a<optgroup label=b><option>The vote passed.</select>",
        # A block tag ends a hidden <p> with the inline tags left open in it.
        "<p hidden>secret <a href=x>link<div>The vote passed.</div>",
    ],
)
def test_visible_text_after_an_unclosed_hidden_element_is_kept(page):
    text = html_to_text(f"<body>{page}</body>")
    assert text == "The vote passed."
    assert quote_in_page("The vote passed.", text)


def test_nested_list_inside_a_hidden_item_stays_hidden():
    page = "<ul><li hidden><ul><li>a<li>b</ul>c<li>shown</ul>"
    assert html_to_text(page) == "shown"
    page = "<ul><li hidden><section><li>a</section>b<li>shown</ul>"
    assert html_to_text(page) == "shown"


def test_many_tags_left_open_in_a_hidden_element_take_linear_time():
    page = (
        "<div hidden>" + "<font>" * 20000 + "<b>x</b>" * 100000
        + "<ul>" + "<li>x" * 20000 + "</div>shown"
    )
    started = time.perf_counter()
    assert html_to_text(page) == "shown"
    assert time.perf_counter() - started < 3


@pytest.mark.parametrize(
    "page",
    [
        # A tag that ends an element around a hidden one left open ends the
        # hidden one too, as a new item ends the item it is in.
        "<ul><li>Old <span hidden>offer<li>The vote passed.</ul>",
        "<p>Old <span hidden>offer<div>The vote passed.</div>",
        "<table><tr><td>Old <b style='display:none'>offer<td>The vote passed.</table>",
        "<dl><dt>Old <span hidden>offer<dd>The vote passed.</dl>",
    ],
)
def test_visible_text_after_the_end_of_an_element_around_a_hidden_one_is_kept(page):
    text = html_to_text(f"<body>{page}<p>Turnout was high.</p></body>")
    assert text == "Old The vote passed. Turnout was high."
    assert quote_in_page("The vote passed.", text)


def test_end_tag_with_nothing_open_to_end_keeps_the_hiding():
    page = "<section><div hidden>a</p>b</span>c</article>d</div>shown</section>"
    assert html_to_text(page) == "shown"
    assert html_to_text("<noscript><span hidden>a</noscript>shown") == "shown"


def test_hidden_elements_in_many_open_ones_take_linear_time():
    page = "<div>" * 20000 + "<p><span hidden>x<div>y</div>" * 20000
    started = time.perf_counter()
    assert html_to_text(page) == " ".join(["y"] * 20000)
    assert time.perf_counter() - started < 3


@pytest.mark.parametrize(
    "page",
    [
        # An SVG icon's <title> is not an HTML title and ends no paragraph.
        "<p>Read <svg style='display:none'><title>arrow</title></svg>on.</p>",
        "<p>Read <span hidden><svg><title>arrow</title></svg> later</span>on.</p>",
        "<p>Read <span hidden><math><mi>x</mi><mtext>y</mtext></math></span>on.</p>",
    ],
)
def test_svg_title_inside_hidden_text_stays_hidden(page):
    assert html_to_text(page) == "Read on."


def test_end_tag_of_another_heading_ends_hidden_text_in_a_heading():
    page = "<h2>Results <span hidden>old</h3><p>The vote passed.</p>"
    assert html_to_text(page) == "Results The vote passed."
    assert html_to_text("<h1>a<span hidden>b</h1>c") == "a c"
    assert html_to_text("<div><span hidden>a</h2>b</div>c") == "c"


def test_hidden_text_in_headings_and_svg_takes_linear_time():
    page = "<h1>" * 20000 + "<svg>" * 20000 + "<p>x</h2>" * 20000
    started = time.perf_counter()
    html_to_text(page)
    assert time.perf_counter() - started < 3

"""Fourth round of review fixes: links in report.md end where the link ends,
long text no longer stalls the link search, and claims that say different
things are no longer merged."""

import time

import pytest

from vfc.claims import Claim, _figures, dedupe_claims
from vfc.report import _md_escape

# 1. Links in escaped text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[see https://example.org/a]", "\\[see <https://example.org/a>\\]"),
        ("„siehe https://example.org/a“.", "„siehe <https://example.org/a>“."),
        ("“https://example.org/a”", "“<https://example.org/a>”"),
        ("见 https://example.org/a。", "见 <https://example.org/a>。"),
        ("see https://example.org/a», then", "see <https://example.org/a>», then"),
        # Guard: a bracket that the link opened stays in it.
        ("see https://example.org/a[1].", "see <https://example.org/a[1]>."),
    ],
)
def test_closing_bracket_and_unicode_punctuation_are_not_part_of_the_link(text, expected):
    assert _md_escape(text) == expected


def test_invalid_e_mail_domain_is_plain_escaped_text():
    # "<a_b@-x.com>" is no autolink in CommonMark, so it showed its brackets.
    assert _md_escape("a_b@-x.com") == "a\\_b@-x.com"
    assert _md_escape("a_b@x-y.com") == "<a_b@x-y.com>"


@pytest.mark.parametrize(
    "text",
    ["a." * 20_000, "https://example.org/" + ")" * 200_000],
    ids=["e-mail-search", "closing-brackets"],
)
def test_long_text_is_escaped_quickly(text):
    started = time.perf_counter()
    _md_escape(text)
    assert time.perf_counter() - started < 1.0


# 2. Claim merging


def _claim(text, start=1.0):
    return Claim(text=text, transcript_span=text, start=start, end=start + 2)


def _kept(*texts):
    claims = [_claim(text, start=1.0 + 2 * index) for index, text in enumerate(texts)]
    return [claim.text for claim in dedupe_claims(claims)]


@pytest.mark.parametrize(
    "texts",
    [
        ("Germany beat Brazil 7-1 in 2014", "Brazil beat Germany 7-1 in 2014"),
        ("Apple sued Samsung over the patent", "Samsung sued Apple over the patent"),
        ("भारत ने पाकिस्तान को हराया", "पाकिस्तान ने भारत को हराया"),
    ],
)
def test_swapped_names_are_different_claims(texts):
    assert _kept(*texts) == list(texts)


@pytest.mark.parametrize(
    "texts",
    [
        ("NASA and ESA launched the probe in 2020", "ESA and NASA launched the probe in 2020"),
        ("NASA, ESA and JAXA launched the probe", "JAXA, NASA and ESA launched the probe"),
        ("Germany won the World Cup in 2014", "In 2014, Germany won the World Cup"),
    ],
)
def test_names_listed_in_another_order_still_merge(texts):
    # Guard: "A and B" is "B and A".
    assert len(_kept(*texts)) == 1


@pytest.mark.parametrize(
    "texts",
    [
        (
            "Most experts agree the vaccine is safe for children",
            "Few experts agree the vaccine is safe for children",
        ),
        (
            "All children are at risk from measles today",
            "Some children are at risk from measles today",
        ),
        (
            "Before 2020 prices rose sharply in Germany",
            "After 2020 prices rose sharply in Germany",
        ),
        (
            "We won the election in a landslide victory",
            "They won the election in a landslide victory",
        ),
    ],
)
def test_meaningful_sentence_start_words_still_count(texts):
    assert _kept(*texts) == list(texts)


def test_negation_moved_to_another_word_is_a_different_claim():
    texts = (
        "The vaccine is not safe, but it is effective",
        "The vaccine is safe, but it is not effective",
    )
    assert _kept(*texts) == list(texts)


def test_short_scales_after_a_figure_count():
    texts = ("Revenue rose to $2.5bn in 2020", "Revenue rose to $2.5m in 2020")
    assert _kept(*texts) == list(texts)
    assert _figures("$3bn") == _figures("$3 billion") == _figures("$3.0bn") == {"3000000000"}
    # Guard: "I'm" has no figure in it.
    assert _figures("I'm sure") == set()

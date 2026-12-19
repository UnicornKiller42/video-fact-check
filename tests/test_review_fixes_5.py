"""Fifth round of review fixes: names mentioned twice, name lists and
clauses, short scales after a space, huge figures, closing brackets outside
ASCII in links."""

import time

import pytest

from vfc.claims import Claim, _figures, _names_reordered, dedupe_claims
from vfc.report import _md_escape


def _kept(*texts):
    claims = [
        Claim(text=text, transcript_span=text, start=1.0 + 2 * index, end=3.0 + 2 * index)
        for index, text in enumerate(texts)
    ]
    return [claim.text for claim in dedupe_claims(claims)]


@pytest.mark.parametrize(
    "texts",
    [
        # The first mention of each name is in the same order; the last is not.
        ("Brazil said Germany beat Brazil 7-1", "Brazil said Brazil beat Germany 7-1"),
        # A comma or ", and" between clauses does not make a list of names.
        (
            "Germany beat Brazil, Argentina beat Chile in 2014",
            "Germany beat Argentina, Brazil beat Chile in 2014",
        ),
        (
            "Germany beat Brazil, and Argentina beat Chile in 2014",
            "Germany beat Argentina, and Brazil beat Chile in 2014",
        ),
    ],
)
def test_swapped_names_stay_apart(texts):
    assert _kept(*texts) == list(texts)


@pytest.mark.parametrize(
    "texts",
    [
        ("NASA, ESA, and JAXA launched the probe", "JAXA, NASA, and ESA launched the probe"),
        # Guard: a name repeated in a fuller claim still merges.
        ("Germany beat Brazil, and Brazil was stunned", "Germany beat Brazil"),
    ],
)
def test_same_names_in_a_list_or_repeated_still_merge(texts):
    assert len(_kept(*texts)) == 1


def test_m_and_k_after_a_space_are_units_not_scales():
    assert len(_kept("The pole is 2.5 m tall in Berlin", "The pole is 2.5 metres tall in Berlin")) == 1
    assert _figures("a 401(k) plan") == {"401"}
    # Guard: written together, or as "bn" after a space, they still scale.
    assert _figures("$2.5m") == {"2500000"}
    assert _figures("$2.5 bn") == {"2500000000"}


def test_huge_figure_with_short_scale_does_not_crash():
    assert _figures("1" * 400 + "k") == {"inf"}


def test_closing_bracket_outside_ascii_that_the_link_opened_stays():
    link = "https://ja.wikipedia.org/wiki/東京（曖昧さ回避）"
    assert _md_escape(link).endswith("%EF%BC%89>")
    # Guard: a closing bracket the link did not open is still left out.
    assert _md_escape("「https://example.org/a」") == "「<https://example.org/a>」"


def test_name_order_check_is_fast_on_long_claims():
    text = " ".join(f"Name{index}" for index in range(5000))
    started = time.perf_counter()
    assert not _names_reordered(text, text)
    assert time.perf_counter() - started < 1.0

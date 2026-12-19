"""Sixth round of review fixes: a fuller claim that names someone again,
and decimal commas."""

import pytest

from vfc.claims import Claim, _figures, dedupe_claims


def _kept(*texts):
    claims = [
        Claim(text=text, transcript_span=text, start=1.0 + 2 * index, end=3.0 + 2 * index)
        for index, text in enumerate(texts)
    ]
    return [claim.text for claim in dedupe_claims(claims)]


@pytest.mark.parametrize(
    "texts",
    [
        (
            "Germany beat Brazil 7-1 in the semi-final",
            "Germany beat Brazil 7-1 in the semi-final, a result Germany celebrated",
        ),
        ("Messi joined Inter Miami in 2023", "Messi joined Inter Miami in 2023, Messi confirmed"),
    ],
)
def test_fuller_claim_that_names_someone_again_still_merges(texts):
    assert _kept(*texts) == [texts[1]]


@pytest.mark.parametrize(
    "texts",
    [
        # Guards: later mentions in another order still keep claims apart.
        ("Brazil said Germany beat Brazil 7-1", "Brazil said Brazil beat Germany 7-1"),
        (
            "Brazil said Germany beat Brazil 7-1",
            "Brazil said Brazil beat Germany 7-1, Germany admitted",
        ),
        ("Germany beat Brazil 7-1", "Brazil beat Germany 7-1, Brazil said"),
    ],
)
def test_later_mentions_in_another_order_stay_apart(texts):
    assert _kept(*texts) == list(texts)


def test_decimal_comma_is_not_a_thousands_comma():
    assert _figures("1,5 Mio") == {"1.5"}
    assert _kept("Die Stadt hat 1,5 Mio Einwohner", "Die Stadt hat 15 Mio Einwohner") == [
        "Die Stadt hat 1,5 Mio Einwohner",
        "Die Stadt hat 15 Mio Einwohner",
    ]
    assert _figures("3,5bn") == _figures("3.5bn") == {"3500000000"}
    # Guards: thousands commas still read as before.
    assert _figures("1,000 people") == {"1000"}
    assert _figures("1,234.5") == {"1234.5"}
    assert _figures("3,500m") == {"3500000000"}

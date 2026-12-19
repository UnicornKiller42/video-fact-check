"""Seventh round of review fixes: a claim whose names come in order inside
another that reverses it, and German thousands dots."""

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
        ("Germany beat Brazil 7-1 in the semi-final", "Germany said Brazil beat Germany 7-1 in the semi-final"),
        ("Apple sued Samsung in 2012", "Apple said Samsung sued Apple in 2012"),
    ],
)
def test_names_in_order_inside_a_reversed_claim_stay_apart(texts):
    assert _kept(*texts) == list(texts)


@pytest.mark.parametrize(
    "texts",
    [
        # Guards: still merge.
        (
            "Germany beat Brazil 7-1 in the semi-final",
            "Germany beat Brazil 7-1 in the semi-final, a result Germany celebrated",
        ),
        ("In 2014 Germany beat Brazil 7-1", "Germany beat Brazil 7-1 in 2014, Germany said"),
    ],
)
def test_fuller_claim_still_merges(texts):
    assert _kept(*texts) == [texts[1]]


def test_german_thousands_dot_is_not_a_decimal_comma():
    assert _kept("Das Ticket kostet 2,50 Euro", "Das Ticket kostet 2.500 Euro") == [
        "Das Ticket kostet 2,50 Euro",
        "Das Ticket kostet 2.500 Euro",
    ]
    # Guards: plain decimals still read as numbers.
    assert _figures("2.5 Euro") == _figures("2,5 Euro") == {"2.5"}
    assert _figures("pi is 3.14159") == {"3.14159"}
    assert _figures("0.125") == {"0.125"}

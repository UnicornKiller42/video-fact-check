"""A lone minus sign before a number is part of the quote.

A token with no letter or digit is skipped when quotes are compared, so a
lone "-" or "..." in Whisper's text does not stop a quote from matching. But
in "Winter is - 40 degrees" the "-" is the sign of the number: skipping it
let the quote "Winter is 40 degrees" pass as found in the transcript, and be
timed there, with the sign dropped. A lone "-", "−" or "–" right before a
number is now kept; between words it is still skipped, and so is "...".
"""

import pytest

from vfc.timestamps import span_bounds, span_in_text


def _timed(text):
    return [
        {"word": word, "start": float(i), "end": i + 0.5}
        for i, word in enumerate(text.split())
    ]


@pytest.mark.parametrize("dash", ["-", "−", "–"])
def test_quote_without_the_sign_is_not_in_the_text(dash):
    text = f"Winter is {dash} 40 degrees here."
    assert not span_in_text("Winter is 40 degrees", text)
    assert span_bounds(_timed(text), "Winter is 40 degrees") is None


@pytest.mark.parametrize("dash", ["-", "−", "–"])
def test_quote_with_the_sign_is_still_found(dash):
    text = f"Winter is {dash} 40 degrees here."
    assert span_in_text(f"Winter is {dash} 40 degrees", text)
    assert span_bounds(_timed(text), f"Winter is {dash} 40 degrees") == (0.0, 4.5)


def test_sign_before_a_figure_with_a_currency_symbol_is_kept():
    text = "The balance was - $40 at the end."
    assert not span_in_text("balance was $40", text)


@pytest.mark.parametrize(
    "text, span",
    [
        ("The program cost - adjusted for inflation - about 280 billion.",
         "program cost adjusted for inflation about 280 billion"),
        ("It cost 280 billion dollars ... 40 more later.", "280 billion dollars 40 more"),
        ("It rose from 10 - to 40 that year.", "rose from 10 to 40"),
    ],
)
def test_dashes_between_words_and_dots_are_still_skipped(text, span):
    assert span_in_text(span, text)
    assert span_bounds(_timed(text), span) is not None

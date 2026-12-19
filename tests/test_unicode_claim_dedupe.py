"""Claim de-duplication reads words in every script, right-to-left ones too."""

from vfc.claims import Claim, dedupe_claims


def _claim(text, start=1.0):
    return Claim(text=text, transcript_span=text, start=start, end=start + 2)


def test_different_cyrillic_claims_with_the_same_number_are_both_kept():
    claims = [
        _claim("Луна находится в 384 тысячах километров от Земли"),
        _claim("Солнце в 384 раза дальше Луны", start=3.0),
    ]
    assert len(dedupe_claims(claims)) == 2


def test_different_hebrew_claims_with_the_same_number_are_both_kept():
    claims = [
        _claim("השמש גדולה פי 109 מכדור הארץ"),
        _claim("קוטר השמש הוא 109 קוטרי כדור הארץ לפי הדובר", start=3.0),
    ]
    assert len(dedupe_claims(claims)) == 2


def test_repeated_arabic_claim_is_merged():
    text = "القمر يبعد ٣٨٤ ألف كيلومتر عن الأرض"
    merged = dedupe_claims([_claim(text), _claim(text + ".", start=2.0)])
    assert len(merged) == 1
    assert merged[0].text == text + "."


def test_accented_claims_that_differ_in_one_word_still_merge():
    claims = [
        _claim("Das Café in Zürich öffnete 1911"),
        _claim("Das Café in Zürich öffnete erst 1911", start=2.0),
    ]
    assert len(dedupe_claims(claims)) == 1


def test_english_dedupe_is_unchanged():
    claims = [
        _claim("Apollo 11 landed on the Moon in 1969"),
        _claim("Apollo 11 landed on the Moon in 1969.", start=2.0),
        _claim("Apollo 12 landed on the Moon in 1969", start=4.0),
    ]
    assert [c.text for c in dedupe_claims(claims)] == [
        "Apollo 11 landed on the Moon in 1969.",
        "Apollo 12 landed on the Moon in 1969",
    ]

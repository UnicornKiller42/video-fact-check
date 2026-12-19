"""Claims that differ in a name or a negation are not merged.

Merging keeps one claim and drops the other unchecked, so two claims that
share most words but name a different place, or say the opposite, must both
stay.
"""

from vfc.claims import Claim, dedupe_claims


def _claim(text, start=1.0):
    return Claim(text=text, transcript_span=text, start=start, end=start + 2)


def _kept(*texts):
    claims = [_claim(text, start=1.0 + 2 * index) for index, text in enumerate(texts)]
    return [claim.text for claim in dedupe_claims(claims)]


def test_claims_naming_different_cities_are_both_kept():
    texts = ("The capital of India is Delhi", "The capital of India is Mumbai")
    assert _kept(*texts) == list(texts)


def test_name_swapped_at_the_start_is_a_different_claim():
    texts = ("China has the largest population", "India has the largest population")
    assert _kept(*texts) == list(texts)


def test_negated_claim_is_kept_apart_from_the_plain_one():
    texts = ("The new vaccine is safe for children", "The new vaccine is not safe for children")
    assert _kept(*texts) == list(texts)
    texts = ("The new vaccine is safe for children", "The new vaccine isn't safe for children")
    assert _kept(*texts) == list(texts)
    texts = ("Armstrong walked on the Moon", "Armstrong never walked on the Moon")
    assert _kept(*texts) == list(texts)


def test_negation_in_another_language_is_kept_apart():
    texts = ("Der Impfstoff ist für Kinder sicher", "Der Impfstoff ist für Kinder nicht sicher")
    assert _kept(*texts) == list(texts)


def test_hindi_claims_naming_different_cities_are_both_kept():
    texts = ("भारत की राजधानी दिल्ली है", "भारत की राजधानी मुंबई है")
    assert _kept(*texts) == list(texts)


def test_hindi_claims_naming_different_countries_are_both_kept():
    texts = ("चीन की जनसंख्या सबसे अधिक है", "भारत की जनसंख्या सबसे अधिक है")
    assert _kept(*texts) == list(texts)


def test_hindi_safe_and_unsafe_are_both_kept():
    texts = ("वैक्सीन सुरक्षित है", "वैक्सीन असुरक्षित है")
    assert _kept(*texts) == list(texts)


def test_same_claim_with_a_filler_word_still_merges():
    assert _kept(
        "The capital of India is Delhi",
        "The capital of India is actually Delhi.",
    ) == ["The capital of India is actually Delhi."]


def test_same_claim_with_different_punctuation_still_merges():
    assert _kept("The new vaccine is not safe for children", "The new vaccine is not safe for children!") == [
        "The new vaccine is not safe for children!"
    ]
    assert _kept("भारत की राजधानी दिल्ली है", "भारत की राजधानी दिल्ली है।") == [
        "भारत की राजधानी दिल्ली है।"
    ]


def test_claim_that_adds_a_name_still_merges_into_the_fuller_one():
    assert _kept(
        "Twelve astronauts landed on the Moon",
        "NASA landed twelve astronauts on the Moon",
    ) == ["NASA landed twelve astronauts on the Moon"]

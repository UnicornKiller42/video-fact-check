"""Third round of review fixes: bare links in report.md keep working, and
claim merging no longer treats sentence-start words or different negation
words as differences."""

import pytest

from vfc.claims import Claim, _words, dedupe_claims
from vfc.report import render_markdown


def _markdown(text):
    """report.md for one claim whose reasoning and quote are `text`."""
    claim = {
        "text": "Claim",
        "transcript_span": "s",
        "start": 1,
        "end": 2,
        "verdict": "supported",
        "reasoning": text,
        "evidence": [{"url": "https://example.org/source", "quote": text}],
    }
    return render_markdown({"input": "talk.mp4", "claims": [claim]})


def _why_and_quote(text):
    md = _markdown(text)
    why = next(line for line in md.splitlines() if line.startswith("- Why: "))
    quote = next(line for line in md.splitlines() if line.startswith("  > "))
    return why[len("- Why: ") :], quote[len("  > ") :]


# 1. Bare links in escaped text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "See https://example.org/page?a=1&b=2 for details.",
            "See <https://example.org/page?a=1&b=2> for details.",
        ),
        (
            "See https://example.org/page#section-2 for details.",
            "See <https://example.org/page#section-2> for details.",
        ),
        (
            "See https://example.org/~user/page for details.",
            "See <https://example.org/~user/page> for details.",
        ),
        (
            "See https://example.org/a_b for details.",
            "See <https://example.org/a_b> for details.",
        ),
        (
            "See www.example.org/p?a=1&b=2 now.",
            "See <https://www.example.org/p?a=1&b=2> now.",
        ),
        ("mail first_last@example.org", "mail <first_last@example.org>"),
    ],
)
def test_bare_link_is_an_autolink_without_backslashes(text, expected):
    why, quote = _why_and_quote(text)
    assert why == expected
    assert quote == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Read https://example.org/a_b.", "Read <https://example.org/a_b>."),
        ("(see https://example.org/a_b), then", "(see <https://example.org/a_b>), then"),
        ("Is it https://example.org/a_b?", "Is it <https://example.org/a_b>?"),
        (
            "See https://en.wikipedia.org/wiki/Mercury_(planet).",
            "See <https://en.wikipedia.org/wiki/Mercury_(planet)>.",
        ),
    ],
)
def test_sentence_punctuation_after_a_link_is_not_part_of_it(text, expected):
    why, _ = _why_and_quote(text)
    assert why == expected


def test_text_around_a_link_is_still_escaped():
    why, _ = _why_and_quote("AT&T says *see* https://example.org/a_b and C#")
    assert why == "AT\\&T says \\*see\\* <https://example.org/a_b> and C\\#"


def test_link_in_claim_text_and_at_the_start_of_a_quote_line():
    md = render_markdown(
        {
            "input": "talk.mp4",
            "claims": [
                {
                    "text": "Per https://example.org/a_b?x=1&y=2",
                    "transcript_span": "s",
                    "start": 1,
                    "end": 2,
                    "evidence": [
                        {"url": "https://example.org/s", "quote": "https://example.org/q#top"}
                    ],
                }
            ],
        }
    )
    assert "## 1. Per <https://example.org/a_b?x=1&y=2>\n" in md
    assert "  > <https://example.org/q#top>\n" in md


def test_text_without_links_is_escaped_as_before():
    # Guard: escaping outside links is unchanged.
    why, quote = _why_and_quote("Written in C# and F#, saved to ~/data | AT&T")
    assert why == "Written in C\\# and F\\#, saved to \\~/data \\| AT\\&T"
    assert quote == why


# 2.-4. Claim merging


def _claim(text, start=1.0):
    return Claim(text=text, transcript_span=text, start=start, end=start + 2)


def _kept(*texts):
    claims = [_claim(text, start=1.0 + 2 * index) for index, text in enumerate(texts)]
    return [claim.text for claim in dedupe_claims(claims)]


@pytest.mark.parametrize(
    "texts",
    [
        (
            "Studies show coffee lowers the risk of type 2 diabetes",
            "Research shows coffee lowers the risk of type 2 diabetes",
        ),
        (
            "Scientists say the vaccine is safe for children",
            "Experts say the vaccine is safe for children",
        ),
        (
            "Coffee is popular. Studies show it lowers the risk of diabetes",
            "Coffee is popular. Research shows it lowers the risk of diabetes",
        ),
    ],
)
def test_paraphrase_with_a_different_sentence_start_merges(texts):
    assert len(_kept(*texts)) == 1


@pytest.mark.parametrize(
    "texts",
    [
        ("China has the largest population", "India has the largest population"),
        ("NASA says the probe launched in 2020", "ESA says the probe launched in 2020"),
    ],
)
def test_names_and_acronyms_at_the_start_still_keep_claims_apart(texts):
    # Guard: these were already kept apart and must stay so.
    assert _kept(*texts) == list(texts)


@pytest.mark.parametrize(
    "texts",
    [
        ("Humans cannot see ultraviolet light", "Humans can't see ultraviolet light"),
        ("Humans cannot see ultraviolet light", "Humans can not see ultraviolet light"),
        (
            "There is no evidence the vaccine causes autism",
            "There is not any evidence the vaccine causes autism",
        ),
        (
            "The vaccine was never shown to cause autism",
            "The vaccine was not shown to cause autism",
        ),
        ("THE VACCINE ISN'T SAFE FOR CHILDREN", "THE VACCINE IS NOT SAFE FOR CHILDREN"),
        ("The PM lives at No. 10 Downing Street", "The PM lives at 10 Downing Street"),
    ],
)
def test_different_negation_words_merge(texts):
    assert len(_kept(*texts)) == 1


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("They cannot", ["They", "can", "not"]),
        ("They can't", ["They", "can", "not"]),
        ("They won't", ["They", "will", "not"]),
        ("THEY WON'T", ["THEY", "WILL", "NOT"]),
        ("IT ISN'T", ["IT", "IS", "NOT"]),
    ],
)
def test_contractions_are_split_into_not(text, words):
    assert _words(text) == words


@pytest.mark.parametrize(
    "texts",
    [
        ("Prices fell in 2020", "Prices didn't fall in 2020"),
        ("THE VACCINE ISN'T SAFE FOR CHILDREN", "THE VACCINE IS SAFE FOR CHILDREN"),
        ("वह कभी दिल्ली नहीं जाता", "वह दिल्ली जाता है"),
    ],
)
def test_negated_and_plain_claims_stay_apart(texts):
    # Guard: a claim with a negation still differs from one without.
    assert _kept(*texts) == list(texts)


def test_hindi_sometimes_is_not_a_negation():
    # "कभी-कभी" means "sometimes"; "कभी नहीं" is caught by "नहीं".
    assert _kept("वह कभी-कभी दिल्ली जाता है", "वह दिल्ली जाता है") == [
        "वह कभी-कभी दिल्ली जाता है"
    ]

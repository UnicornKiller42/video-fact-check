from pathlib import Path

from vfc.quotes import filter_quotes, quote_in_page

PAGE = (Path(__file__).parent / "fixtures" / "page.txt").read_text()


def test_keeps_verbatim_quote():
    evidence = [
        {
            "url": "https://example.test/apollo",
            "quote": "twelve astronauts walked on the Moon between 1969 and 1972.",
        }
    ]
    kept = filter_quotes(evidence, {"https://example.test/apollo": PAGE})
    assert len(kept) == 1
    assert kept[0]["quote"] in PAGE


def test_drops_quote_not_in_page():
    evidence = [
        {
            "url": "https://example.test/apollo",
            "quote": "NASA landed fifty astronauts on Mars in 1969.",
        }
    ]
    assert filter_quotes(evidence, {"https://example.test/apollo": PAGE}) == []


def test_whitespace_folded_still_verbatim_words():
    page = "twelve   astronauts\nwalked on the Moon"
    evidence = [
        {
            "url": "https://example.test/a",
            "quote": "twelve astronauts walked on the Moon",
        }
    ]
    kept = filter_quotes(evidence, {"https://example.test/a": page})
    assert len(kept) == 1


def test_unknown_url_dropped():
    evidence = [{"url": "https://not-fetched.test", "quote": "twelve astronauts"}]
    assert filter_quotes(evidence, {"https://example.test/apollo": PAGE}) == []


def test_quote_must_match_whole_words():
    page = "The astronauts returned safely."
    evidence = [{"url": "https://example.test/a", "quote": "stronauts returned saf"}]
    assert filter_quotes(evidence, {"https://example.test/a": page}) == []
    evidence = [{"url": "https://example.test/a", "quote": "astronauts returned safely."}]
    assert len(filter_quotes(evidence, {"https://example.test/a": page})) == 1


def _kept(quote: str, page: str) -> int:
    evidence = [{"url": "https://example.test/a", "quote": quote}]
    return len(filter_quotes(evidence, {"https://example.test/a": page}))


def test_straight_quote_matches_curly_page():
    assert _kept("the mission's \"goal\" was met", "Yes, the mission\u2019s \u201cgoal\u201d was met.") == 1


def test_curly_quote_matches_straight_page():
    assert _kept("the mission\u2019s \u201cgoal\u201d was met", "Yes, the mission's \"goal\" was met.") == 1


def test_dashes_match_hyphen():
    assert _kept("1969 - 1972", "From 1969 \u2013 1972 they flew.") == 1
    assert _kept("Moon\u2014twice", "they reached the Moon-twice.") == 1


def test_nbsp_matches_space():
    assert _kept("12 astronauts walked", "In total 12\u00a0astronauts walked there.") == 1


def test_soft_hyphen_and_zero_width_dropped():
    assert _kept("sustainable energy", "fully sus\u00adtain\u00adable ener\u200bgy\ufeff sources") == 1


def test_line_break_hyphenation_joined():
    assert _kept("sustainable data centres", "more sus-\ntainable data centres") == 1
    # A real compound that breaks at a line end still matches with its hyphen.
    assert _kept("a well-known result", "this is a well-\n  known result") == 1


def test_original_quote_text_returned():
    quote = "the mission's \"goal\""
    evidence = [{"url": "https://example.test/a", "quote": quote}]
    kept = filter_quotes(evidence, {"https://example.test/a": "So the mission\u2019s \u201cgoal\u201d."})
    assert kept[0]["quote"] == quote


def test_partial_word_still_rejected_after_normalising():
    assert _kept("ustainable data", "more sus-\ntainable data centres") == 0
    assert _kept("ission's goal", "the mission\u2019s goal") == 0


def test_quote_cannot_start_inside_a_line_broken_word():
    assert not quote_in_page("tainable data", "Our sus-\ntainable data shows it.")
    assert quote_in_page("sustainable data", "Our sus-\ntainable data shows it.")


def test_quote_cannot_end_inside_a_page_word():
    # "by 9" is not on a page that says "by 95%": the figure would change.
    assert not quote_in_page("cut emissions by 9", "We cut emissions by 95% last year.")
    assert quote_in_page("cut emissions by 95%", "We cut emissions by 95% last year.")


def test_ligature_in_quote_matches_plain_page_letters():
    # The model reads the raw page text, so it may copy a PDF ligature ("ﬃ").
    assert quote_in_page("more eﬃcient cooling", "A more efficient cooling loop.")

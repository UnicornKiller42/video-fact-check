from pathlib import Path

from vfc.quotes import filter_quotes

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

"""span_bounds splits the timed words once per transcript, not once per
claim, and still times every quote as before.

parse_claims calls span_bounds for each claim against the same words; on a
two-hour transcript with 200 claims the words were split 200 times. The
expected bounds below were recorded from span_bounds before the words were
cached."""

import pytest

from vfc import timestamps
from vfc.timestamps import span_bounds


def _timed(text):
    return [
        {"word": " " + w, "start": float(i), "end": i + 0.5}
        for i, w in enumerate(text.split())
    ]


EN = _timed(
    "NASA landed on the Moon in 1969. Apollo 11 cost 25 billion dollars, "
    "a well-known fact. Prices doubled, so...we didn't wait. Winter is - 40 degrees "
    "and growth was 5% or -5% or 1,000 people. Prices doubled again near the end. "
    "Apollo 11-- was “famous” and NASA's budget grew 1.5 percent."
)
ZH = [{"word": w, "start": float(i), "end": i + 0.5} for i, w in enumerate(
    ["阿波罗", "11", "号", "在", "1969", "年", "登月", "，", "气温", "-", "40", "度", "，",
     "增长", "5", "%", "，", "阿波罗", "11", "号", "很", "有名", "。"])]
JA = [{"word": w, "start": float(i), "end": i + 0.5} for i, w in enumerate(
    ["アポロ", "11号", "は", "1969年", "に", "月面", "着陸", "した", "。"])]
TH = [{"word": w, "start": float(i), "end": i + 0.5} for i, w in enumerate(
    ["อพอลโล", " 11", "ลงจอด", "บน", "ดวงจันทร์", "ปี", " 1969"])]

# (words, quote, near, bounds recorded before the cache)
CASES = [
    (EN, "NASA landed on the Moon", None, (0.0, 4.5)),
    (EN, "nasa landed, on the moon.", None, (0.0, 4.5)),
    (EN, "in 1969", None, (5.0, 6.5)),
    (EN, "Apollo 11 cost 25 billion dollars", None, (7.0, 12.5)),
    (EN, "Apollo 1", None, None),
    (EN, "a well known fact", None, (13.0, 15.5)),
    (EN, "a well-known fact.", None, (13.0, 15.5)),
    (EN, "Prices doubled", None, (16.0, 17.5)),
    (EN, "Prices doubled", 60.0, (35.0, 36.5)),
    (EN, "prices doubled", 3.0, (16.0, 17.5)),
    (EN, "Prices doubled", 25.5, (16.0, 17.5)),
    (EN, "didn't wait", None, (19.0, 20.5)),
    (EN, "didn’t wait", None, (19.0, 20.5)),
    (EN, "so...we", None, (18.0, 18.5)),
    (EN, "Winter is 40 degrees", None, None),
    (EN, "Winter is - 40 degrees", None, (21.0, 25.5)),
    (EN, "Winter is −40 degrees", None, None),
    (EN, "growth was 5%", None, (27.0, 29.5)),
    (EN, "growth was 5", None, None),
    (EN, "or -5%", None, (30.0, 31.5)),
    (EN, "or 5%", None, None),
    (EN, "1000 people", None, (33.0, 34.5)),
    (EN, "1,000 people", None, (33.0, 34.5)),
    (EN, "grew 1.5 percent", None, (48.0, 50.5)),
    (EN, "grew 1", None, None),
    (EN, "NASA's budget", None, (46.0, 47.5)),
    (EN, "famous", None, (44.0, 44.5)),
    (EN, "Apollo 11", None, (7.0, 8.5)),
    (EN, "Apollo 11", 70.0, (41.0, 42.5)),
    (EN, "zebra crossing", None, None),
    (EN, "", None, None),
    (EN, "   ", None, None),
    (EN, "...", None, None),
    (ZH, "阿波罗11号", None, (0.0, 2.5)),
    (ZH, "阿波罗11号", 18.0, (17.0, 19.5)),
    (ZH, "阿波罗 11 号在", None, (0.0, 3.5)),
    (ZH, "１１号，在", None, (1.0, 3.5)),
    (ZH, "阿波罗1", None, None),
    (ZH, "气温40度", None, None),
    (ZH, "气温 - 40 度", None, (8.0, 11.5)),
    (ZH, "增长5%", None, (13.0, 15.5)),
    (ZH, "增长5", None, None),
    (ZH, "月球背面", None, None),
    (JA, "アポロ11号は1969年に", None, (0.0, 4.5)),
    (JA, "月面着陸", None, (5.0, 6.5)),
    (JA, "アポロ1号", None, None),
    (TH, "อพอลโล 11", None, (0.0, 1.5)),
    (TH, "ลงจอดบนดวงจันทร์", None, (2.0, 4.5)),
    (TH, "ดาวอังคาร", None, None),
    ([], "anything", None, None),
    ([], "阿波罗", None, None),
]


@pytest.mark.parametrize("words, span, near, expected", CASES)
def test_span_bounds_unchanged(words, span, near, expected):
    assert span_bounds(words, span, near=near) == expected


def test_span_bounds_unchanged_with_cold_and_warm_cache():
    timestamps._word_tokens.cache_clear()
    timestamps._word_letters.cache_clear()
    first = [span_bounds(w, s, near=n) for w, s, n, _ in CASES]
    second = [span_bounds(w, s, near=n) for w, s, n, _ in CASES]
    assert first == second == [expected for *_, expected in CASES]


def test_words_are_split_once_for_many_claims(monkeypatch):
    timestamps._word_tokens.cache_clear()
    timestamps._word_letters.cache_clear()
    calls = {"tokens": 0, "letters": 0}
    token_parts, letters = timestamps._token_parts, timestamps._letters

    def counted_token_parts(tokens):
        if len(tokens) == len(EN):
            calls["tokens"] += 1
        return token_parts(tokens)

    def counted_letters(pieces):
        if len(pieces) == len(ZH):
            calls["letters"] += 1
        return letters(pieces)

    monkeypatch.setattr(timestamps, "_token_parts", counted_token_parts)
    monkeypatch.setattr(timestamps, "_letters", counted_letters)
    for _ in range(20):
        assert span_bounds(EN, "Prices doubled", near=60.0) == (35.0, 36.5)
        assert span_bounds(EN, "zebra crossing") is None
        assert span_bounds(ZH, "阿波罗11号", near=18.0) == (17.0, 19.5)
    assert calls == {"tokens": 1, "letters": 1}


def test_changed_words_are_split_again():
    # The cache is keyed on the words' text, not on the list: editing a
    # word in place must not return the old bounds.
    words = _timed("prices doubled last year")
    assert span_bounds(words, "prices doubled") == (0.0, 1.5)
    words[0]["word"] = " costs"
    assert span_bounds(words, "prices doubled") is None
    assert span_bounds(words, "costs doubled") == (0.0, 1.5)


def test_word_caches_are_bounded():
    assert timestamps._word_tokens.cache_info().maxsize <= 8
    assert timestamps._word_letters.cache_info().maxsize <= 8
    for k in range(20):
        span_bounds(_timed(f"word{k} here"), f"word{k}")
    assert timestamps._word_tokens.cache_info().currsize <= 8

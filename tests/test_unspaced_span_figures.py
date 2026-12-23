"""Letter-by-letter matching of a Chinese, Japanese or Thai quote keeps
the marks that make a figure: a minus sign, a range dash, a slash, a colon,
a per-mille sign or a decimal comma. "40度" is not "-40度", "35亿" is not
"3-5亿" and "12杯" is not "1/2杯"."""

import pytest

from vfc.timestamps import span_bounds, span_in_text


def _word(text, start, end):
    return {"word": text, "start": start, "end": end}


@pytest.mark.parametrize(
    "span, text",
    [
        ("气温40度", "今天气温-40度。"),
        ("气温 40 度", "今天气温 −40 度。"),
        ("气温-40度", "今天气温40度。"),
        ("增长35亿", "增长3-5亿。"),
        ("喝12杯水", "喝1/2杯水。"),
        ("比分31", "比分3:1。"),
        ("第12个", "第1、2个。"),
        ("增长5的人", "增长5‰的人。"),
        ("增长15亿", "增长1,5亿。"),
    ],
)
def test_quote_that_drops_a_figure_mark_is_not_found(span, text):
    assert not span_in_text(span, text)


def test_quote_that_drops_a_minus_sign_is_not_timed():
    words = [_word("气温", 0.0, 0.5), _word("-", 0.5, 0.6), _word("40", 0.6, 0.9), _word("度", 0.9, 1.0)]
    assert span_bounds(words, "气温40度") is None
    assert span_bounds(words, "气温 - 40 度") == (0.0, 1.0)


@pytest.mark.parametrize(
    "span, text",
    [
        ("增长1000亿", "增长1,000亿。"),  # a thousands comma
        ("增长１，０００亿", "增长1000亿。"),
        ("气温 - 40 度", "今天气温−40度。"),
        ("增长3.5亿", "增长 3.5 亿。"),
        ("阿波罗11号，在1969年", "阿波罗11号在1969年登月。"),
        ("增长5‰的人", "增长 5 ‰ 的人。"),
    ],
)
def test_same_figure_written_another_way_is_found(span, text):
    assert span_in_text(span, text)

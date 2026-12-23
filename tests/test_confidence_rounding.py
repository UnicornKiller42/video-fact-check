"""A confidence just below 1 or just above 0 is not rounded to certainty.

The model often writes "99.5%" or 0.996, read as 0.995 and 0.996. report.html
rounded those to "100%" and report.md to "0.99" or "1.00", so the two reports
disagreed and the HTML one claimed full certainty that report.json does not
have. 0.004 showed as "0%" and "0.00". Both reports now show the same rounded
percentage, kept between 1% and 99% unless the value is exactly 0 or 1.
"""

import math

import pytest

from vfc.report import render_html, render_markdown


def _report(confidence):
    return {
        "input": "talk.mp3",
        "claims": [
            {
                "text": "Claim.",
                "transcript_span": "Claim",
                "start": 1.0,
                "end": 2.0,
                "verdict": "supported",
                "confidence": confidence,
                "evidence": [{"url": "https://example.org/a", "quote": "Claim."}],
            }
        ],
    }


def _shown(confidence):
    page = render_html(_report(confidence))
    md = render_markdown(_report(confidence))
    html_conf = page.split('<span class="conf">', 1)[1].split("<", 1)[0]
    md_conf = md.split("(confidence ", 1)[1].split(")", 1)[0]
    return html_conf, md_conf


@pytest.mark.parametrize(
    "value, html_conf, md_conf",
    [
        (0.995, "99%", "0.99"),
        (0.996, "99%", "0.99"),
        (0.9999, "99%", "0.99"),
        (0.004, "1%", "0.01"),
        (0.0001, "1%", "0.01"),
        (1.0, "100%", "1.00"),
        (1, "100%", "1.00"),
        (0.0, "0%", "0.00"),
        (0, "0%", "0.00"),
        (0.85, "85%", "0.85"),
        (0.125, "13%", "0.13"),
        (0.7, "70%", "0.70"),
    ],
)
def test_html_and_markdown_show_the_same_confidence(value, html_conf, md_conf):
    assert _shown(value) == (html_conf, md_conf)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, True, None, "0.8"])
def test_unusable_confidence_shows_as_not_available(value):
    # report.json writes NaN and infinity as null and a bool as true or
    # false; neither is a confidence, so both reports say n/a.
    assert _shown(value) == ("n/a", "n/a")


@pytest.mark.parametrize("value, shown", [(-0.5, ("0%", "0.00")), (3, ("100%", "1.00"))])
def test_out_of_range_confidence_is_kept_in_bounds(value, shown):
    assert _shown(value) == shown

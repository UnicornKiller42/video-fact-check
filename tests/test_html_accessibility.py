"""report.html reads sensibly to a screen reader."""

import re

from vfc.report import render_html


def _report(confidence=0.8, verdict="supported"):
    return {
        "input": "talk.mp3",
        "claims": [
            {
                "text": "Unemployment fell by 5 percent.",
                "transcript_span": "unemployment fell by five percent",
                "start": 1.0,
                "end": 2.0,
                "verdict": verdict,
                "confidence": confidence,
                "reasoning": "The statistics office says so.",
                "evidence": [],
            }
        ],
    }


def _text(fragment):
    """What a screen reader reads: the markup without tags."""
    return " ".join(re.sub(r"<[^>]+>", "", fragment).split())


def test_confidence_is_read_as_confidence_not_a_bare_percentage():
    page = render_html(_report())
    conf = re.search(r'<span class="conf">(.*?)</span></span>', page).group(0)
    assert _text(conf) == "80% confidence"
    # The word is there for screen readers only; the page still shows "80%".
    assert '<span class="visually-hidden"> confidence</span>' in conf
    assert ".visually-hidden {" in page


def test_missing_confidence_is_labelled_too():
    page = render_html(_report(confidence=None))
    conf = re.search(r'<span class="conf">(.*?)</span></span>', page).group(0)
    assert _text(conf) == "n/a confidence"


def test_each_claim_heading_names_its_verdict():
    # The badge comes before the heading, so moving by headings skipped it.
    page = render_html(_report(verdict="contradicted"))
    heading = re.search(r"<h2[^>]*>.*?</h2>", page).group(0)
    assert _text(heading) == "Unemployment fell by 5 percent. Verdict: contradicted."
    # Sighted readers still see the claim alone, with the badge above it.
    assert '<span class="visually-hidden"> Verdict: contradicted.</span></h2>' in heading
    assert '<span class="badge" style="background:#b42318">contradicted</span>' in page


def test_verdict_in_the_heading_is_escaped():
    page = render_html(_report(verdict="<b>odd</b>"))
    heading = re.search(r"<h2[^>]*>.*?</h2>", page).group(0)
    assert "<b>" not in heading
    assert "Verdict: &lt;b&gt;odd&lt;/b&gt;." in heading


def test_report_sits_in_one_main_landmark_with_the_footer_outside():
    page = render_html(_report())
    assert page.count("<main>") == 1 and page.count("</main>") == 1
    main = page[page.index("<main>") : page.index("</main>")]
    assert "<h1>Fact-check</h1>" in main
    assert '<article class="claim' in main
    assert "<footer>" not in main
    assert page.index("</main>") < page.index("<footer>")


def test_report_without_claims_has_a_main_landmark_too():
    page = render_html({"input": "talk.mp3", "claims": []})
    main = page[page.index("<main>") : page.index("</main>")]
    assert "<h1>Fact-check</h1>" in main


def _youtube_report():
    report = _report()
    report["input"] = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    return report


def test_timestamp_link_says_it_plays_the_video_at_that_time():
    page = render_html(_youtube_report())
    link = re.search(r'<span class="time">(<a [^>]*>.*?</a>)</span>', page).group(1)
    assert 'href="https://www.youtube.com/watch?v=dQw4w9WgXcQ&amp;t=1s"' in link
    # The name starts with the visible range, so "click 0:01" still works.
    assert _text(link) == "0:01–0:02, play in video"
    assert '0:01–0:02<span class="visually-hidden">, play in video</span></a>' in link


def test_timestamp_link_from_stored_video_id_is_described_too():
    report = _report()
    report["video_id"] = "dQw4w9WgXcQ"
    page = render_html(report)
    time = re.search(r'<span class="time">(.*?)</span>\s*<span class="badge"', page, re.S).group(1)
    assert _text(time) == "0:01–0:02, play in video"


def test_timestamp_without_a_video_link_is_left_as_plain_text():
    page = render_html(_report())
    time = re.search(r'<span class="time">(.*?)</span>\s*<span class="badge"', page, re.S).group(1)
    assert time == "0:01–0:02"
    assert "play in video" not in page


def test_markdown_timestamp_keeps_its_plain_link_text():
    from vfc.report import render_markdown

    text = render_markdown(_youtube_report())
    assert "- Time: [0:01–0:02](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=1s)" in text
    assert "play in video" not in text

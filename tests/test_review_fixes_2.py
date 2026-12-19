"""Second round of report fixes: a stored video ID gets the same check as one
read from a URL, and "|" cannot turn a quote into a table."""

import pytest

from vfc.report import render_html, render_markdown


def _report(video_id, quote=None, text="Claim"):
    claim = {"text": text, "transcript_span": "s", "start": 1, "end": 2, "verdict": "supported"}
    if quote is not None:
        claim["evidence"] = [{"url": "https://example.org/a", "quote": quote}]
    return {"input": "/videos/talk.mp4", "video_id": video_id, "claims": [claim]}


# 1. video_id stored in the report


@pytest.mark.parametrize(
    "video_id",
    ["x)<img src=x>", "abc\n", "abc def", "abc&t=0s", "abc)", 42, ["abc"]],
)
def test_invalid_stored_video_id_gives_plain_timestamps(video_id):
    report = _report(video_id)
    md = render_markdown(report)
    assert "- Time: 0:01–0:02\n" in md
    assert "youtube.com" not in md
    page = render_html(report)
    assert "youtube.com" not in page
    assert "<img" not in page


def test_valid_stored_video_id_still_links():
    report = _report("dQw4w9WgXcQ")
    assert (
        "- Time: [0:01–0:02](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=1s)"
        in render_markdown(report)
    )
    assert 'href="https://www.youtube.com/watch?v=dQw4w9WgXcQ&amp;t=1s"' in render_html(report)


# 2. "|" in quotes and other text


def test_quote_with_table_rows_stays_plain_text():
    md = render_markdown(_report(None, quote="| a | b |\n| --- | --- |\n| 1 | 2 |"))
    assert "  > \\| a \\| b \\|" in md
    assert "  > \\| --- \\| --- \\|" in md
    assert "  > \\| 1 \\| 2 \\|" in md
    for line in md.splitlines():
        assert not line.lstrip("> ").startswith("|")


def test_pipe_in_claim_text_is_escaped():
    md = render_markdown(_report(None, text="a | b"))
    assert "## 1. a \\| b" in md

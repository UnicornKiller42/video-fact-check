import pytest

from vfc.report import render_html, render_markdown
from vfc.timestamps import youtube_deep_link, youtube_video_id


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=x%29%20%3Cimg%20src%3Dx%3E",
        "https://www.youtube.com/watch?v=abc)[x](javascript:alert(1))",
        "https://youtu.be/abc%22onmouseover%3D1",
        "https://www.youtube.com/shorts/a%20b",
        "https://www.youtube.com/watch?v=",
    ],
)
def test_malformed_video_id_gives_no_id_and_no_link(url):
    assert youtube_video_id(url) is None
    assert youtube_deep_link(url, 5) is None


def test_real_ids_are_kept():
    assert youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert youtube_video_id("https://youtu.be/abc123XYZ_-") == "abc123XYZ_-"
    assert youtube_video_id("https://m.youtube.com/live/Ab-_9") == "Ab-_9"


def test_crafted_input_url_cannot_inject_into_the_timestamp_link():
    source = "https://www.youtube.com/watch?v=x%29%20%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E"
    report = {
        "input": source,
        "video_id": youtube_video_id(source),
        "claims": [{"text": "c", "start": 1.0, "end": 2.0, "verdict": "supported"}],
    }
    md = render_markdown(report)
    assert "<img" not in md
    assert "- Time: 0:01–0:02" in md
    assert "<img" not in render_html(report)

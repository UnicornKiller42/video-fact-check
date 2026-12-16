from vfc.timestamps import format_timestamp, span_bounds, youtube_deep_link


def test_format_timestamp():
    assert format_timestamp(0) == "0:00"
    assert format_timestamp(65.4) == "1:05"
    assert format_timestamp(3661) == "1:01:01"


def test_youtube_deep_link_watch_and_short():
    assert (
        youtube_deep_link("https://www.youtube.com/watch?v=abc123XYZ_-", 90)
        == "https://www.youtube.com/watch?v=abc123XYZ_-&t=90s"
    )
    assert (
        youtube_deep_link("https://youtu.be/abc123XYZ_-", 12.8)
        == "https://www.youtube.com/watch?v=abc123XYZ_-&t=12s"
    )


def test_non_youtube_has_no_deep_link():
    assert youtube_deep_link("https://vimeo.com/1", 10) is None
    assert youtube_deep_link("/tmp/clip.mp4", 10) is None


def test_span_bounds_from_words():
    words = [
        {"word": "In", "start": 0.0, "end": 0.2},
        {"word": "1969", "start": 0.2, "end": 0.6},
        {"word": "NASA", "start": 0.6, "end": 1.0},
    ]
    start, end = span_bounds(words, "1969 NASA")
    assert start == 0.2
    assert end == 1.0

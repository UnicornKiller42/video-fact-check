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


def test_span_bounds_ignores_word_punctuation_and_case():
    words = [
        {"word": "the", "start": 3.4, "end": 3.5},
        {"word": "mission", "start": 3.5, "end": 3.9},
        {"word": "cost", "start": 3.9, "end": 4.2},
        {"word": "25", "start": 4.2, "end": 4.5},
        {"word": "billion", "start": 4.5, "end": 4.9},
        {"word": "dollars.", "start": 4.9, "end": 5.4},
    ]
    assert span_bounds(words, "cost 25 billion dollars") == (3.9, 5.4)
    assert span_bounds(words, "The mission") == (3.4, 3.9)


def test_span_bounds_repeated_span_prefers_occurrence_near_hint():
    words = [
        {"word": "prices", "start": 1.0, "end": 1.4},
        {"word": "doubled", "start": 1.4, "end": 1.9},
        {"word": "and", "start": 50.0, "end": 50.2},
        {"word": "prices", "start": 50.2, "end": 50.6},
        {"word": "doubled", "start": 50.6, "end": 51.0},
    ]
    assert span_bounds(words, "prices doubled") == (1.0, 1.9)
    assert span_bounds(words, "prices doubled", near=50.0) == (50.2, 51.0)


def test_format_timestamp_hour_rollover_and_truncation():
    # Seconds are cut, not rounded, the same as the &t= of the deep link:
    # 59.9 s is still "0:59", and 3599.9 s stays under the hour.
    assert format_timestamp(59.9) == "0:59"
    assert format_timestamp(60) == "1:00"
    assert format_timestamp(3599.9) == "59:59"
    assert format_timestamp(3600) == "1:00:00"
    assert format_timestamp(36000) == "10:00:00"
    assert format_timestamp(-5) == "0:00"

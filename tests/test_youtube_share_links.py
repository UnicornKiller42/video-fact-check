import pytest

import vfc.pipeline as pipeline


@pytest.mark.parametrize(
    "source, key",
    [
        ("https://youtu.be/abc?si=Xy12_shareToken", "https://youtu.be/abc"),
        ("https://youtu.be/abc?t=42", "https://youtu.be/abc"),
        ("https://youtu.be/abc?si=one&t=42#top", "https://youtu.be/abc"),
        (
            "https://www.youtube.com/watch?v=abc&t=42s&si=x",
            "https://www.youtube.com/watch?v=abc",
        ),
        (
            "https://www.youtube.com/watch?feature=share&v=abc&list=PL1&index=3",
            "https://www.youtube.com/watch?v=abc",
        ),
        ("https://www.youtube.com/shorts/abc?feature=share", "https://www.youtube.com/shorts/abc"),
    ],
)
def test_share_and_time_parameters_do_not_change_the_transcript_key(source, key):
    assert pipeline.transcript_cache_key(source) == key


def test_plain_links_keep_their_key():
    for url in ("https://youtu.be/abc", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"):
        assert pipeline.transcript_cache_key(url) == url


def test_other_sites_keep_their_query():
    url = "https://vimeo.com/123?h=abc"
    assert pipeline.transcript_cache_key(url) == url

"""Review of video IDs, chunk seams and URL dedupe (patches 1, 5, 7, 10)."""

import pytest

from vfc.search import dedupe_results
from vfc.timestamps import youtube_video_id
from vfc.transcribe import _merge_chunks, normalize_url


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/embed/videoseries?list=PLx0sYbCqOb8TBPRdmBHs5Iftvv9TPboYG",
        "https://www.youtube.com/embed/live_stream?channel=UCx",
        "https://www.youtube-nocookie.com/embed/videoseries?list=PLx",
    ],
)
def test_playlist_and_channel_embeds_give_no_video_id(url):
    assert youtube_video_id(url) is None


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?start=5",
        "https://youtube-nocookie.com/embed/dQw4w9WgXcQ",
        "https://www.youtube.com:443/watch?v=dQw4w9WgXcQ",
        "https://WWW.YouTube.com/watch?v=dQw4w9WgXcQ&t=1s",
    ],
)
def test_nocookie_embeds_and_ports_give_the_id(url):
    assert youtube_video_id(url) == "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ",
        "https://youtube.com@evil.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube-nocookie.com/watch?v=dQw4w9WgXcQ",
        "https://[youtube.com/watch?v=dQw4w9WgXcQ",
    ],
)
def test_other_hosts_still_give_no_id(url):
    assert youtube_video_id(url) is None


@pytest.mark.parametrize(
    "source", ["m.youtube.com/watch?v=dQw4w9WgXcQ", "music.youtube.com/watch?v=dQw4w9WgXcQ"]
)
def test_bare_mobile_and_music_links_are_urls(source, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert normalize_url(source) == "https://" + source


def _word(text, start):
    return {"word": text, "start": start, "end": start + 0.3}


def test_seam_inside_a_hyphenated_word_writes_the_hyphen_once():
    results = [
        ("it is well-known", [_word("it", 598.0), _word("is", 598.5), _word("well", 600.4), _word("known", 601.3)]),
        ("well-known fact", [_word("well", 600.4), _word("known", 601.3), _word("fact", 602.0)]),
    ]
    text = _merge_chunks(results)["text"]
    assert text.count("-") == 1
    assert text.count("known") == 1


def test_seam_keeps_a_dash_between_two_spaces():
    results = [
        ("a fact — and", [_word("a", 598.0), _word("fact", 600.4), _word("and", 601.3)]),
        ("fact — and more", [_word("fact", 600.4), _word("and", 601.3), _word("more", 602.0)]),
    ]
    assert _merge_chunks(results)["text"] == "a fact — and more"


def test_seam_keeps_punctuation_with_its_word():
    results = [
        ("He said, \"yes", [_word("He", 598.0), _word("said", 600.4), _word("yes", 601.3)]),
        ("said, \"yes it is", [_word("said", 600.4), _word("yes", 601.3), _word("it", 602.0), _word("is", 602.3)]),
    ]
    assert _merge_chunks(results)["text"] == "He said, \"yes it is"


def test_unreadable_result_url_does_not_end_the_search():
    results = [{"url": "http://[oops/x"}, {"url": "https://a.com/"}, {"url": "http://a.com"}]
    assert [item["url"] for item in dedupe_results(results, 5)] == ["http://[oops/x", "https://a.com/"]

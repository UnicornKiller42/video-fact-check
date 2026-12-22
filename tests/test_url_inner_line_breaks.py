import pytest

import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod
from vfc.timestamps import youtube_deep_link


@pytest.mark.parametrize(
    "source, expected",
    [
        ("https://youtube.com/watch?v=abc\nname", "https://youtube.com/watch?v=abcname"),
        ("https://youtube.com/watch?v=abc\tname", "https://youtube.com/watch?v=abcname"),
        ("https://youtube.com/watch?v=abc\r\nname", "https://youtube.com/watch?v=abcname"),
        ("youtu.be/ab\nc", "https://youtu.be/abc"),
        ("https://vimeo.com/12\n34", "https://vimeo.com/1234"),
    ],
)
def test_line_break_or_tab_inside_a_url_is_dropped_everywhere(monkeypatch, tmp_path, source, expected):
    # The video ID was read with the line break dropped, as urllib and
    # browsers do, while yt-dlp, the cache key of a non-YouTube link and
    # the report's input got the URL with it. All now get the same URL.
    monkeypatch.chdir(tmp_path)
    url = transcribe_mod.normalize_url(source)
    assert url == expected
    assert pipeline.transcript_cache_key(source) == pipeline.transcript_cache_key(expected)


def test_deep_link_names_the_id_yt_dlp_is_given(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    url = transcribe_mod.normalize_url("https://youtube.com/watch?v=abc\nname")
    assert "\n" not in url
    assert youtube_deep_link(url, 3725) == "https://www.youtube.com/watch?v=abcname&t=3725s"


def test_line_break_in_a_local_file_name_is_kept(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert transcribe_mod.normalize_url("talk\nnotes.mp4") is None

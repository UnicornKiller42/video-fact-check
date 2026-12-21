import pytest

import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod
from vfc.timestamps import youtube_deep_link


@pytest.mark.parametrize(
    "source",
    [
        "https://youtu.be/abc ",
        " https://youtu.be/abc",
        "https://youtu.be/abc\n",
        "\tyoutu.be/abc ",
    ],
)
def test_space_around_a_pasted_url_is_dropped(monkeypatch, tmp_path, source):
    monkeypatch.chdir(tmp_path)
    assert transcribe_mod.normalize_url(source) == "https://youtu.be/abc"
    url = transcribe_mod.normalize_url(source)
    assert youtube_deep_link(url, 12) == "https://www.youtube.com/watch?v=abc&t=12s"
    assert pipeline.transcript_cache_key(source) == "https://youtu.be/abc"


def test_spaces_inside_a_local_file_name_are_kept(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / " talk.mp4").write_text("x")
    assert transcribe_mod.normalize_url(" talk.mp4") is None
    assert transcribe_mod.normalize_url("talk.mp4 ") is None


def test_local_folder_named_like_a_url_with_spaces_stays_a_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / " youtu.be").mkdir()
    (tmp_path / " youtu.be" / "abc").write_text("local")
    assert transcribe_mod.normalize_url(" youtu.be/abc") is None

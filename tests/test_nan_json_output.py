"""vfc writes no bare NaN or Infinity, which JSON readers refuse.

A transcript cached before word times were checked could hold a NaN or
infinite word time. When a moved file found it by its hash, the copy kept
under the file's own key was written as read, NaN and all. report.json
goes through render_json, which turns them into null; the dump now
refuses any that get past it.
"""

import json
import math

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache


def _strict(text):
    def refuse(token):
        raise ValueError(f"bare {token} in JSON")

    return json.loads(text, parse_constant=refuse)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_moved_file_transcript_copy_has_no_nan(tmp_path, value):
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"not really a video")
    cache = DiskCache(tmp_path / "cache")
    content, own = pipeline.transcript_cache_keys(str(video))
    cache.set("transcript", content, {
        "text": "NASA landed here.",
        "words": [
            {"word": "NASA", "start": 0.0, "end": 0.4},
            {"word": "landed", "start": value, "end": 0.9},
            {"word": "here.", "start": 1.0, "end": 1.4},
        ],
    })
    transcript, _keys = pipeline._find_transcript(cache, str(video), remember=True)
    assert [word["word"] for word in transcript["words"]] == ["NASA", "here."]
    saved = _strict(cache._path("transcript", own).read_text())
    assert [word["word"] for word in saved["words"]] == ["NASA", "here."]


def test_report_json_refuses_nan_past_render_json(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "render_json", lambda report: {"confidence": math.nan})
    with pytest.raises(ValueError):
        pipeline._write_report({"claims": []}, tmp_path / "out")
    assert not (tmp_path / "out" / "report.json").exists()

"""Segment texts from local faster-whisper are joined like the API's chunks.

Joining every segment with a space put a space between two Chinese or
Japanese sentences, and a double space for a segment with no text, so a
quote the model copied across two segments without that space was left out
as "not in the transcript".
"""

import json
import sys
import types
from pathlib import Path

from vfc.claims import parse_claims
from vfc.transcribe import _faster_whisper


class _Word:
    def __init__(self, word, start, end):
        self.word, self.start, self.end = word, start, end


class _Segment:
    def __init__(self, text, words):
        self.text, self.words = text, words


def _fake_faster_whisper(monkeypatch, segments):
    class WhisperModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, audio, word_timestamps=False):
            return iter(segments), None

    module = types.ModuleType("faster_whisper")
    module.WhisperModel = WhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", module)


def test_chinese_segments_are_joined_without_a_space(monkeypatch):
    _fake_faster_whisper(
        monkeypatch,
        [
            _Segment("阿波罗11号于1969年登月。", [_Word("阿波罗11号于1969年登月。", 0.0, 2.0)]),
            _Segment("那是人类第一次。", [_Word("那是人类第一次。", 2.0, 3.5)]),
        ],
    )
    transcript = _faster_whisper(Path("/home/jdoe/clip.wav"))
    assert transcript["text"] == "阿波罗11号于1969年登月。那是人类第一次。"

    raw = json.dumps(
        {"claims": [{"text": "Apollo 11 landed in 1969.", "transcript_span": "1969年登月。那是人类第一次"}]}
    )
    skipped = []
    claims = parse_claims(raw, transcript, skipped=skipped)
    assert skipped == []
    assert [(c.start, c.end) for c in claims] == [(0.0, 3.5)]


def test_english_segments_keep_one_space_and_empty_segments_add_none(monkeypatch):
    _fake_faster_whisper(
        monkeypatch,
        [
            _Segment(" It cost $5.", [_Word(" It", 0.0, 0.2), _Word(" cost", 0.2, 0.5), _Word(" $5.", 0.5, 0.9)]),
            _Segment("   ", []),
            _Segment(" That was 1969.", [_Word(" That", 1.0, 1.2), _Word(" was", 1.2, 1.4), _Word(" 1969.", 1.4, 2.0)]),
        ],
    )
    transcript = _faster_whisper(Path("/home/jdoe/clip.wav"))
    assert transcript["text"] == "It cost $5. That was 1969."
    assert [w["word"] for w in transcript["words"]] == ["It", "cost", "$5.", "That", "was", "1969."]

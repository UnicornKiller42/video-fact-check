"""Word times that are not finite numbers never reach the claims.

Local faster-whisper words were taken as they came, and a cached
transcript is read with json.loads, which turns a bare NaN or Infinity
into a float. A claim quoting such a word got that time, which stopped
report.md and report.html at the very end of the run. Such words are now
dropped, as the Whisper API path already did, and a claim on them falls
back to the model's own time.
"""

import json
import math
import sys
import types
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.cache import DiskCache
from vfc.transcribe import _faster_whisper

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
VIDEO = "https://www.youtube.com/watch?v=abcdefghijk"
ODD = [math.nan, math.inf, -math.inf]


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


@pytest.mark.parametrize("value", ODD)
@pytest.mark.parametrize("field", ["start", "end"])
def test_local_whisper_drops_words_with_odd_times(monkeypatch, value, field):
    times = {"start": 0.5, "end": 0.9}
    times[field] = value
    _fake_faster_whisper(monkeypatch, [
        _Segment(" NASA landed here.", [
            _Word(" NASA", 0.0, 0.4),
            _Word(" landed", times["start"], times["end"]),
            _Word(" here.", 1.0, 1.4),
        ]),
    ])
    transcript = _faster_whisper(Path("clip.wav"))
    assert transcript["text"] == "NASA landed here."
    assert transcript["words"] == [
        {"word": "NASA", "start": 0.0, "end": 0.4},
        {"word": "here.", "start": 1.0, "end": 1.4},
    ]


@pytest.mark.parametrize("value", ODD)
def test_cached_transcript_with_odd_word_times(monkeypatch, tmp_path, value):
    transcript = json.loads(FIXTURE.read_text())
    words = transcript["words"]
    assert words[2]["word"] == "NASA"
    words[2]["start"] = value
    words[-1]["end"] = value
    cache_dir = tmp_path / "cache"
    # Written as vfc writes it: json.dump puts a bare NaN or Infinity in the file.
    DiskCache(cache_dir).set("transcript", pipeline.transcript_cache_key(VIDEO), transcript)

    reply = {"claims": [
        {"text": "NASA landed twelve astronauts on the Moon.",
         "transcript_span": "NASA landed twelve astronauts on the Moon", "start": 0.6, "end": 3.0},
        {"text": "The mission cost 25 billion dollars.",
         "transcript_span": "the mission cost 25 billion dollars", "start": 3.4, "end": 5.4},
    ]}

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps(reply)
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    def no_transcription(*args, **kwargs):
        raise AssertionError("the cached transcript should be used")

    monkeypatch.setattr(pipeline, "prepare_audio", no_transcription)
    monkeypatch.setattr(pipeline, "transcribe", no_transcription)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    out = tmp_path / "out"
    report = pipeline.run(
        VIDEO, out_dir=out, cache_dir=cache_dir, model=None,
        provider=None, max_claims=5, dry_run=False,
    )
    claims = report["claims"]
    assert len(claims) == 2
    for claim in claims:
        assert math.isfinite(claim["start"]) and math.isfinite(claim["end"])
    # Neither quote can be timed from the words now, so the model's times stand.
    assert (claims[0]["start"], claims[0]["end"]) == (0.6, 3.0)
    assert claims[1]["start"] == 3.4
    saved = json.loads((out / "report.json").read_text())
    assert [c["start"] for c in saved["claims"]] == [0.6, 3.4]

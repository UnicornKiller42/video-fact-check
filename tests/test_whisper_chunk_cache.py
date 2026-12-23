import json
import wave
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod
from vfc.cache import DiskCache
from vfc.errors import ServiceError

CLAIMS = json.dumps({"claims": []})


def _fake_ffmpeg(monkeypatch):
    """Write three ten-minute chunks of audio whose samples follow the input file.

    It uses 100 frames a second, so the file stays small; a changed input
    file gives chunks with other bytes.
    """

    def fake_run(cmd, check, capture_output, stdin=None):
        assert cmd[0] == "ffmpeg"
        first = Path(cmd[cmd.index("-i") + 1]).read_bytes()[:1]
        seconds = 2 * transcribe_mod.CHUNK_SECONDS + 30
        # Each second sounds different, so no two chunks hold the same bytes.
        frames = b"".join((first + bytes([s % 256])) * 100 for s in range(seconds))
        with wave.open(cmd[-1], "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(100)
            out.writeframes(frames)

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)


def _fake_whisper(monkeypatch, uploaded, fail_on=None):
    def fake_request(chunk):
        n = int(Path(chunk).stem.removeprefix("chunk"))
        uploaded.append(n)
        if n == fail_on:
            raise ServiceError("The OpenAI Whisper API request failed: HTTP 429 Too Many Requests")
        return {"text": f"part {n}", "words": [{"word": f" w{n}", "start": 3.0, "end": 3.5}]}

    monkeypatch.setattr(transcribe_mod, "_whisper_request", fake_request)


@pytest.fixture
def audio(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    _fake_ffmpeg(monkeypatch)
    path = tmp_path / "talk.wav"
    path.write_bytes(b"ab")
    return path


def test_rerun_after_failed_chunk_uploads_only_the_missing_chunks(audio, monkeypatch, tmp_path):
    cache = DiskCache(tmp_path / "cache")
    uploaded = []
    _fake_whisper(monkeypatch, uploaded, fail_on=2)
    with pytest.raises(ServiceError):
        transcribe_mod.transcribe(audio, cache=cache)
    assert uploaded == [0, 1, 2]

    uploaded.clear()
    _fake_whisper(monkeypatch, uploaded)
    result = transcribe_mod.transcribe(audio, cache=cache)

    assert uploaded == [2]
    assert result["text"] == "part 0 part 1 part 2"
    assert [w["start"] for w in result["words"]] == [3.0, 603.0, 1203.0]


def test_changed_audio_or_model_does_not_reuse_cached_chunks(audio, monkeypatch, tmp_path):
    cache = DiskCache(tmp_path / "cache")
    uploaded = []
    _fake_whisper(monkeypatch, uploaded)
    transcribe_mod.transcribe(audio, cache=cache)
    assert uploaded == [0, 1, 2]

    uploaded.clear()
    audio.write_bytes(b"cd")
    transcribe_mod.transcribe(audio, cache=cache)
    assert uploaded == [0, 1, 2]

    uploaded.clear()
    monkeypatch.setattr(transcribe_mod, "WHISPER_MODEL", "whisper-2")
    transcribe_mod.transcribe(audio, cache=cache)
    assert uploaded == [0, 1, 2]


def test_unreadable_cached_chunk_is_uploaded_again(audio, monkeypatch, tmp_path):
    cache = DiskCache(tmp_path / "cache")
    uploaded = []
    _fake_whisper(monkeypatch, uploaded)
    transcribe_mod.transcribe(audio, cache=cache)
    for path in (tmp_path / "cache" / "whisper-chunk").iterdir():
        path.write_text(json.dumps(["not", "a", "reply"]))

    uploaded.clear()
    result = transcribe_mod.transcribe(audio, cache=cache)
    assert uploaded == [0, 1, 2]
    assert result["text"] == "part 0 part 1 part 2"


def test_cli_rerun_after_whisper_429_pays_only_for_the_missing_chunk(
    audio, monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(pipeline, "complete", lambda *args: CLAIMS)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    argv = [str(audio), "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "cache")]
    uploaded = []
    _fake_whisper(monkeypatch, uploaded, fail_on=1)
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert "429" in str(exc.value.code)
    assert uploaded == [0, 1]

    uploaded.clear()
    _fake_whisper(monkeypatch, uploaded)
    cli.main(argv)
    assert uploaded == [1, 2]
    assert (tmp_path / "out" / "report.html").exists()

    # The whole transcript is cached as before, so a third run uploads nothing.
    uploaded.clear()
    cli.main(argv)
    assert uploaded == []


@pytest.mark.parametrize(
    "entry",
    [
        {"text": 5},
        {"words": "x"},
        {"segments": 3},
        {"text": "part 0", "words": {"0": "w0"}},
        {"text": "part 0", "words": ["w0"]},
        {"text": ["part", "0"], "words": []},
    ],
)
def test_cached_chunk_with_the_wrong_shape_is_uploaded_again(entry, audio, monkeypatch, tmp_path):
    cache = DiskCache(tmp_path / "cache")
    uploaded = []
    _fake_whisper(monkeypatch, uploaded)
    transcribe_mod.transcribe(audio, cache=cache)
    for path in (tmp_path / "cache" / "whisper-chunk").iterdir():
        path.write_text(json.dumps(entry))

    uploaded.clear()
    result = transcribe_mod.transcribe(audio, cache=cache)
    assert uploaded == [0, 1, 2]
    assert result["text"] == "part 0 part 1 part 2"
    assert [w["start"] for w in result["words"]] == [3.0, 603.0, 1203.0]

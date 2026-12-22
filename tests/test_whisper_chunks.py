import json
import wave
from pathlib import Path

import vfc.transcribe as transcribe_mod


def _fake_ffmpeg(monkeypatch, chunk_count, calls):
    """Write a WAV just long enough for chunk_count ten-minute chunks.

    It uses 100 frames a second, so the file stays small.
    """

    def fake_run(cmd, check, capture_output, stdin=None):
        calls.append(cmd)
        assert cmd[0] == "ffmpeg"
        seconds = (chunk_count - 1) * transcribe_mod.CHUNK_SECONDS + 30
        with wave.open(cmd[-1], "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(100)
            out.writeframes(b"\0\0" * 100 * seconds)

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)


def test_api_path_splits_into_ten_minute_chunks_and_offsets_words(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    calls = []
    _fake_ffmpeg(monkeypatch, 3, calls)
    uploaded = []

    def fake_request(chunk):
        n = int(Path(chunk).stem.removeprefix("chunk"))
        uploaded.append(n)
        return {
            "text": f"part {n}",
            "words": [{"word": f" w{n}", "start": 3.0, "end": 3.5}],
        }

    monkeypatch.setattr(transcribe_mod, "_whisper_request", fake_request)
    audio = tmp_path / "talk.wav"
    audio.write_text("pcm")

    result = transcribe_mod.transcribe(audio)

    assert uploaded == [0, 1, 2]
    assert result["text"] == "part 0 part 1 part 2"
    assert result["words"] == [
        {"word": "w0", "start": 3.0, "end": 3.5},
        {"word": "w1", "start": 603.0, "end": 603.5},
        {"word": "w2", "start": 1203.0, "end": 1203.5},
    ]
    # One ffmpeg call re-encodes the input to 16 kHz mono WAV.
    (cmd,) = calls
    assert cmd[cmd.index("-i") + 1] == str(audio)
    assert cmd[cmd.index("-ar") + 1] == "16000"
    assert cmd[cmd.index("-ac") + 1] == "1"


def test_local_whisper_path_does_not_chunk(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    calls = []
    _fake_ffmpeg(monkeypatch, 3, calls)
    seen = []
    monkeypatch.setattr(
        transcribe_mod, "_faster_whisper", lambda audio: seen.append(audio) or {"text": ""}
    )
    audio = tmp_path / "talk.wav"
    audio.write_text("pcm")
    transcribe_mod.transcribe(audio)
    assert seen == [audio]
    assert calls == []


class _Resp:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps({"text": "hi", "words": []}).encode()


def test_upload_uses_a_fixed_safe_filename(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    sent = []
    monkeypatch.setattr(
        transcribe_mod.urllib.request, "urlopen", lambda req, timeout: sent.append(req) or _Resp()
    )
    chunk = tmp_path / 'my "talk".wav'
    chunk.write_bytes(b"RIFF")
    assert transcribe_mod._whisper_request(chunk)["text"] == "hi"
    body = sent[0].data
    assert b'filename="audio.wav"' in body
    assert b'my "talk"' not in body

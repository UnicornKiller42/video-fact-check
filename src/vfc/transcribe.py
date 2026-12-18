"""Transcription with the OpenAI Whisper API or local faster-whisper."""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tempfile
import uuid
import urllib.request
from pathlib import Path
from typing import Any

from vfc.errors import NETWORK_ERRORS, ServiceError, service_error

WHISPER_SERVICE = "OpenAI Whisper API"


_SCHEME = re.compile(r"^(https?)://", re.IGNORECASE)
_BARE_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "youtu.be"}


def normalize_url(source: str) -> str | None:
    """Return source as an http(s) URL, or None when it is a local path.

    The scheme is matched in any case and lowercased. A YouTube link typed
    without a scheme gets https:// unless a local path by that name exists.
    """
    match = _SCHEME.match(source)
    if match:
        return match.group(1).lower() + "://" + source[match.end() :]
    host = source.split("/", 1)[0].lower()
    if host in _BARE_YOUTUBE_HOSTS and "/" in source and not Path(source).exists():
        return "https://" + source
    return None


def is_url(source: str) -> bool:
    return normalize_url(source) is not None


def run_tool(cmd: list[str]) -> str:
    """Run ffmpeg, ffprobe or yt-dlp and turn failures into one readable message.

    Returns whatever the tool printed to stdout.
    """
    tool = cmd[0]
    try:
        result = subprocess.run(cmd, check=True, capture_output=True)
    except FileNotFoundError:
        raise SystemExit(
            f"{tool} is not installed or not on PATH. Install it and run vfc again."
        ) from None
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr or b""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        lines = [line for line in stderr.splitlines() if line.strip()][-5:]
        detail = "\n".join(lines) if lines else f"exit status {exc.returncode}"
        raise SystemExit(f"{tool} failed:\n{detail}") from None
    stdout = getattr(result, "stdout", None) or b""
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8", errors="replace")
    return stdout


def media_duration(path: Path) -> float | None:
    """Length of a local media file in seconds, or None if ffprobe can't tell."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        "-i",
        str(path),
    ]
    try:
        output = run_tool(cmd)
    except SystemExit:
        return None
    try:
        seconds = float(output.strip())
    except ValueError:
        return None
    return seconds if seconds > 0 else None


def extract_audio(source: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(dest),
    ]
    run_tool(cmd)


def download_audio(url: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    template = str(dest_dir / "audio.%(ext)s")
    cmd = [
        "yt-dlp",
        "-x",
        "--audio-format",
        "wav",
        "--force-overwrites",
        # A watch?v=...&list=... link would otherwise fetch the whole list
        # into the same audio file; a bare playlist link gets its first video.
        "--no-playlist",
        "--playlist-items",
        "1",
        "-o",
        template,
        url,
    ]
    run_tool(cmd)
    wavs = sorted(dest_dir.glob("audio.*"))
    if not wavs:
        raise SystemExit("yt-dlp did not produce an audio file")
    wav = wavs[0]
    if wav.suffix.lower() != ".wav":
        converted = dest_dir / "audio.wav"
        extract_audio(wav, converted)
        return converted
    return wav


def transcribe(audio: Path) -> dict[str, Any]:
    if os.environ.get("OPENAI_API_KEY"):
        return _openai_whisper(audio)
    return _faster_whisper(audio)


# The Whisper API takes at most 25 MB per upload. Ten minutes of 16 kHz
# mono 16-bit WAV is about 19 MB, so each chunk stays under the limit.
CHUNK_SECONDS = 600


def _openai_whisper(audio: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="vfc-chunks-") as tmp:
        pattern = Path(tmp) / "chunk%03d.wav"
        # Always re-encode, even WAV input, so chunk sizes are predictable.
        run_tool(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(audio),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "segment",
                "-segment_time",
                str(CHUNK_SECONDS),
                str(pattern),
            ]
        )
        chunks = sorted(Path(tmp).glob("chunk*.wav"))
        if not chunks:
            raise SystemExit("ffmpeg did not produce any audio to transcribe.")
        texts = []
        words = []
        for index, chunk in enumerate(chunks):
            offset = index * CHUNK_SECONDS
            payload = _whisper_request(chunk)
            text = (payload.get("text") or "").strip()
            if text:
                texts.append(text)
            raw_words = payload.get("words")
            for word in raw_words if isinstance(raw_words, list) else []:
                timed = _timed_word(word, offset)
                if timed is not None:
                    words.append(timed)
    return {"text": " ".join(texts), "words": words}


def _timed_word(word: Any, offset: float) -> dict[str, Any] | None:
    """One Whisper word with its times moved by offset, or None if unreadable.

    A word whose start or end is not a number has no place in the timeline,
    so it is left out rather than stopping the whole transcription.
    """
    if not isinstance(word, dict):
        return None
    try:
        start = float(word.get("start") or 0)
        end = float(word.get("end") or 0)
    except (TypeError, ValueError, OverflowError):
        return None
    if not (math.isfinite(start) and math.isfinite(end)):
        return None
    return {
        "word": str(word.get("word") or "").strip(),
        "start": start + offset,
        "end": end + offset,
    }


def _whisper_request(chunk: Path) -> dict[str, Any]:
    boundary = uuid.uuid4().hex
    file_bytes = chunk.read_bytes()
    parts = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="model"\r\n\r\n',
        b"whisper-1\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="response_format"\r\n\r\n',
        b"verbose_json\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="timestamp_granularities[]"\r\n\r\n',
        b"word\r\n",
        f"--{boundary}\r\n".encode(),
        (
            'Content-Disposition: form-data; name="file"; filename="audio.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode(),
        file_bytes,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)
    req = urllib.request.Request(
        "https://api.openai.com/v1/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    # A bad key, a rate limit, a dropped connection or a reply that is not
    # JSON ends the run with one line naming the service, not a traceback.
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            payload = json.loads(resp.read().decode())
    except NETWORK_ERRORS as exc:
        raise service_error(WHISPER_SERVICE, exc) from exc
    if not isinstance(payload, dict):
        raise ServiceError(
            f"The {WHISPER_SERVICE} request failed: the reply was not a JSON object"
        )
    return payload


def _faster_whisper(audio: Path) -> dict[str, Any]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise SystemExit(
            "OPENAI_API_KEY is unset and faster-whisper is not installed. "
            "Install the local extra: pip install 'video-fact-check[local]'"
        ) from exc
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(audio), word_timestamps=True)
    words = []
    texts = []
    for segment in segments:
        texts.append(segment.text.strip())
        for word in segment.words or []:
            words.append(
                {"word": word.word.strip(), "start": float(word.start), "end": float(word.end)}
            )
    return {"text": " ".join(texts), "words": words}


def prepare_audio(source: str, work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    url = normalize_url(source)
    if url:
        return download_audio(url, work)
    path = Path(source)
    if not path.exists():
        raise SystemExit(f"file not found: {source}")
    if path.suffix.lower() == ".wav":
        return path
    dest = work / "audio.wav"
    extract_audio(path, dest)
    return dest


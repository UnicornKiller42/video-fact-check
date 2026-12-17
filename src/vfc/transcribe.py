"""Transcription with the OpenAI Whisper API or local faster-whisper."""

from __future__ import annotations

import json
import os
import subprocess
import uuid
import urllib.request
from pathlib import Path
from typing import Any


def run_tool(cmd: list[str]) -> None:
    """Run ffmpeg or yt-dlp and turn failures into one readable message."""
    tool = cmd[0]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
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


def _openai_whisper(audio: Path) -> dict[str, Any]:
    boundary = uuid.uuid4().hex
    file_bytes = audio.read_bytes()
    chunks = [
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
            f'Content-Disposition: form-data; name="file"; filename="{audio.name}"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode(),
        file_bytes,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(chunks)
    req = urllib.request.Request(
        "https://api.openai.com/v1/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        payload = json.loads(resp.read().decode())
    words = []
    for word in payload.get("words") or []:
        words.append(
            {
                "word": (word.get("word") or "").strip(),
                "start": float(word.get("start") or 0),
                "end": float(word.get("end") or 0),
            }
        )
    return {"text": payload.get("text") or "", "words": words}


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
    if source.startswith("http://") or source.startswith("https://"):
        return download_audio(source, work)
    path = Path(source)
    if not path.exists():
        raise SystemExit(f"file not found: {source}")
    if path.suffix.lower() == ".wav":
        return path
    dest = work / "audio.wav"
    extract_audio(path, dest)
    return dest


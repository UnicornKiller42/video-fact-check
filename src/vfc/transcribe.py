"""Transcription with the OpenAI Whisper API or local faster-whisper."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import unicodedata
import uuid
import wave
import urllib.request
from pathlib import Path
from typing import Any

from vfc.cache import DiskCache
from vfc.display import show_message, show_one_line, show_path
from vfc.errors import NETWORK_ERRORS, ServiceError, service_error, with_retries
from vfc.keys import env_key
from vfc.timestamps import _norm

WHISPER_SERVICE = "OpenAI Whisper API"
WHISPER_MODEL = "whisper-1"
# The "local" extra in pyproject.toml; keep the two in step.
FASTER_WHISPER_REQUIREMENT = "faster-whisper>=1.0.3"

# Oldest yt-dlp without a published advisory; keep in step with pyproject.toml.
YT_DLP_MIN_VERSION = "2026.07.04"
_YT_DLP_VERSION = re.compile(r"(\d{4})\.(\d{1,2})\.(\d{1,2})")
_YT_DLP_VERSION_TIMEOUT = 15  # seconds; a hung yt-dlp must not stall the run
_yt_dlp_checked = False


_SCHEME = re.compile(r"^(https?)://", re.IGNORECASE)
_BARE_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}


def normalize_url(source: str) -> str | None:
    """Return source as an http(s) URL, or None when it is a local path.

    The scheme is matched in any case and lowercased. A YouTube link typed
    without a scheme gets https:// unless a local path by that name exists.
    Spaces and line breaks around a pasted URL are dropped: kept, they made
    the input a missing file or lost the report's links to the video.
    Tabs and line breaks inside a URL are dropped too, as urllib and
    browsers do: the video ID was read without them, but yt-dlp, the cache
    key and the report got the URL with them.
    """
    text = source.strip()
    match = _SCHEME.match(text)
    if match:
        return match.group(1).lower() + "://" + _drop_breaks(text[match.end() :])
    host = _drop_breaks(text.split("/", 1)[0]).lower()
    if host in _BARE_YOUTUBE_HOSTS and "/" in text and not Path(source).exists():
        return "https://" + _drop_breaks(text)
    return None


_BREAKS = str.maketrans("", "", "\t\r\n")


def _drop_breaks(text: str) -> str:
    """text without tabs and line breaks, the ones urllib drops from a URL."""
    return text.translate(_BREAKS)


def backslash_host_message(url: str) -> str | None:
    """An error when a backslash comes before the URL's path, else None.

    urllib ends the host only at "/", "?" or "#", so it reads the host of
    "https://evil.com\\@youtube.com/watch?v=abc" as youtube.com. Browsers,
    and possibly yt-dlp, read the backslash as "/" and the host as
    evil.com, so the report's links and the transcript's cache key would
    name a YouTube video while the audio might come from elsewhere.
    """
    rest = url.split("://", 1)[1] if "://" in url else url
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if "\\" not in authority:
        return None
    # The link is typed by the user, so it is shown on one line, as a path
    # is: urllib keeps U+2028 and U+2029, which end a line in a log viewer.
    return (
        "link has a backslash before its path, which browsers, and possibly "
        f"yt-dlp, read as another host: {show_one_line(url)}"
    )


def is_url(source: str) -> bool:
    return normalize_url(source) is not None


# Every character str.splitlines ends a line at: besides line feed and
# carriage return, vertical tab, form feed, U+001C to U+001E, NEL, U+2028
# and U+2029.
_LINE_BREAK = re.compile("[\n\r\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")


def run_tool(cmd: list[str]) -> str:
    """Run ffmpeg, ffprobe or yt-dlp and turn failures into one readable message.

    Returns whatever the tool printed to stdout.
    """
    tool = cmd[0]
    try:
        # No tool here reads stdin: files and links are arguments. Left
        # open, ffprobe or yt-dlp could eat the next names of a
        # `while read` loop that runs vfc.
        result = subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise SystemExit(
            f"{tool} is not installed or not on PATH. Install it and run vfc again."
        ) from None
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr or b""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        # ffmpeg and ffprobe echo the input path: a line break in it would
        # start a line that passes for a message of its own.
        for arg in sorted(map(str, cmd), key=len, reverse=True):
            if _LINE_BREAK.search(arg):
                stderr = stderr.replace(arg, show_path(arg))
        lines = [show_message(line) for line in stderr.splitlines() if line.strip()][-5:]
        detail = "\n".join(lines) if lines else f"exit status {exc.returncode}"
        raise SystemExit(f"{tool} failed:\n{detail}") from None
    stdout = getattr(result, "stdout", None) or b""
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8", errors="replace")
    return stdout


def ffmpeg_input(path: Path) -> str:
    """The path as ffmpeg and ffprobe should read it.

    ffmpeg takes "name:" at the start of an input as a protocol, so a file
    called "talk: part 1.mp4" fails with "Protocol not found". The file:
    prefix makes it read such a name as a plain local file. It also keeps a
    file named "-" from being read as stdin; other names starting with "-"
    are already read as files after -i.
    """
    text = str(path)
    return "file:" + text if ":" in text or text == "-" else text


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
        ffmpeg_input(path),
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
        # Without it ffmpeg reads stdin as keys: in a `while read` loop it
        # ate the next names, and a "q" in them cut the audio short.
        "-nostdin",
        "-y",
        "-i",
        ffmpeg_input(source),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(dest),
    ]
    run_tool(cmd)


def yt_dlp_version(text: str) -> tuple[int, int, int] | None:
    """Release date in a yt-dlp --version line, or None if it can't be read.

    Accepts "2026.07.04", "2026.7.4" and nightlies like "2026.07.04.123456".
    """
    match = _YT_DLP_VERSION.search(text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def warn_if_old_yt_dlp() -> None:
    """Warn once on stderr when the yt-dlp on PATH is older than the minimum.

    The run goes on either way; a version that can't be read, or a
    yt-dlp that doesn't answer within 15 seconds, is ignored.
    """
    global _yt_dlp_checked
    if _yt_dlp_checked:
        return
    _yt_dlp_checked = True
    try:
        result = subprocess.run(
            ["yt-dlp", "--version"],
            check=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=_YT_DLP_VERSION_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):  # includes TimeoutExpired
        return
    stdout = getattr(result, "stdout", None) or b""
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8", errors="replace")
    found = yt_dlp_version(stdout)
    minimum = yt_dlp_version(YT_DLP_MIN_VERSION)
    if found is None or minimum is None or found >= minimum:
        return
    shown = "{:04d}.{:02d}.{:02d}".format(*found)
    print(
        f"warning: yt-dlp {shown} is older than {YT_DLP_MIN_VERSION}, "
        "which fixes known security advisories. Upgrade with: pip install -U yt-dlp",
        file=sys.stderr,
    )


def live_stream_message(url: str) -> str:
    return f"{show_one_line(url)} is a live stream; run vfc on it again once the stream has ended"


# Leftovers yt-dlp can write beside the media: partial downloads, metadata
# and thumbnails. None of them is audio.
_NOT_MEDIA = {".json", ".ytdl", ".jpg", ".jpeg", ".png", ".webp"}


def _pick_download(dest_dir: Path) -> Path | None:
    """audio.wav if yt-dlp made it, else the first other audio or video file."""
    wav = dest_dir / "audio.wav"
    if wav.is_file():
        return wav
    for path in sorted(dest_dir.glob("audio.*")):
        suffixes = [s.lower() for s in path.suffixes]
        # A name like "audio." has no suffixes before Python 3.14 and "."
        # from 3.14 on; either way it is not a known media file.
        if not path.is_file() or not suffixes or ".temp" in suffixes:
            continue
        last = suffixes[-1]
        if last == "." or last in _NOT_MEDIA or last.startswith(".part"):
            continue
        return path
    return None


def download_audio(url: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    warn_if_old_yt_dlp()
    template = str(dest_dir / "audio.%(ext)s")
    cmd = [
        "yt-dlp",
        # The user's yt-dlp config could add --write-info-json (whose file
        # the audio.* glob below would pick up), -k, --no-download,
        # --download-archive and more that break or change the run.
        "--ignore-config",
        "-x",
        "--audio-format",
        "wav",
        "--force-overwrites",
        # A watch?v=...&list=... link would otherwise fetch the whole list
        # into the same audio file; a bare playlist link gets its first video.
        "--no-playlist",
        "--playlist-items",
        "1",
        # A stream that is still live would be recorded until it ends,
        # hours later, before anything is transcribed. yt-dlp skips it.
        "--match-filter",
        "!is_live",
        "-o",
        template,
        url,
    ]
    output = run_tool(cmd)
    wav = _pick_download(dest_dir)
    if wav is None:
        if "!is_live" in output:
            raise SystemExit(live_stream_message(url))
        raise SystemExit("yt-dlp did not produce an audio file")
    if wav.suffix.lower() != ".wav":
        converted = dest_dir / "audio.wav"
        extract_audio(wav, converted)
        return converted
    return wav


def transcribe(audio: Path, cache: DiskCache | None = None) -> dict[str, Any]:
    """Transcribe audio; with a cache, each Whisper API chunk is kept as it arrives."""
    if env_key("OPENAI_API_KEY"):
        return _openai_whisper(audio, cache)
    return _faster_whisper(audio)


# The Whisper API takes at most 25 MB per upload. Ten minutes of 16 kHz
# mono 16-bit WAV is about 19 MB, so each chunk stays under the limit.
CHUNK_SECONDS = 600
# Each chunk runs this much past the start of the next one, so a word said
# across a boundary is heard whole by at least one upload. 602 seconds is
# still about 19 MB.
CHUNK_OVERLAP_SECONDS = 2


def _write_chunks(audio: Path, folder: Path) -> list[Path]:
    """Cut a WAV into CHUNK_SECONDS pieces that overlap by CHUNK_OVERLAP_SECONDS.

    Chunk k starts at k * CHUNK_SECONDS. A chunk already runs into the
    next CHUNK_OVERLAP_SECONDS, so audio that ends within them gets no
    chunk of its own: such a chunk would hold nothing new, and could be a
    single frame.
    """
    chunks = []
    with wave.open(str(audio), "rb") as src:
        rate = src.getframerate()
        total = src.getnframes()
        step = CHUNK_SECONDS * rate
        overlap = CHUNK_OVERLAP_SECONDS * rate
        span = step + overlap
        stop = max(total - overlap, 1) if total else 0
        for index, first in enumerate(range(0, stop, step)):
            src.setpos(first)
            frames = src.readframes(min(span, total - first))
            chunk = folder / f"chunk{index:03d}.wav"
            with wave.open(str(chunk), "wb") as dst:
                dst.setparams(src.getparams())
                dst.writeframes(frames)
            chunks.append(chunk)
    return chunks


def _merge_chunks(results: list[tuple[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    """Join per-chunk text and timed words, dropping the overlap's repeats.

    results holds each chunk's text and its words, already moved to video
    time. Halfway through each overlap is a cut: words starting before it
    come from the earlier chunk, the rest from the later one. A word said
    across the plain boundary starts before the cut, so the earlier chunk's
    whole copy is kept and the later chunk's clipped copy is dropped.

    The two chunks time the same word a little differently, so a word said
    right at the cut could start before it in one chunk and after it in the
    other, and be written twice or not at all. So the later chunk picks up
    after its own copy of the earlier chunk's last word when it has one
    nearby, and goes by the cut only when it has none. A copy counts only
    when the words before it match the words already kept, so a nearby
    second "the" in "the the" is not taken for it.
    """
    texts: list[str] = []
    words: list[dict[str, Any]] = []
    joined = ""
    last = len(results) - 1
    for index, (text, chunk_words) in enumerate(results):
        high = (index + 1) * CHUNK_SECONDS + CHUNK_OVERLAP_SECONDS / 2
        text_low, text_high = -math.inf, math.inf
        later = results[index + 1] if index < last else ("", [])
        if not later[1]:
            # The later chunk has no timed words, so none of the overlap's
            # words will be kept from it: keep all of them from this one.
            # Its text, if it has some, runs from its own start, so this
            # chunk's text stops there.
            high = math.inf
            if later[0]:
                text_high = (index + 1) * CHUNK_SECONDS
        if index:
            low = index * CHUNK_SECONDS + CHUNK_OVERLAP_SECONDS / 2
            if not results[index - 1][1]:
                # The earlier chunk has no timed words, so none of the
                # overlap's words were kept from it: keep all of them from
                # this one. Its text, if it has some, runs to the end of the
                # overlap, so this chunk's text starts there.
                low = -math.inf
                if results[index - 1][0]:
                    text_low = index * CHUNK_SECONDS + CHUNK_OVERLAP_SECONDS
            after = _copy_of(words, chunk_words, index * CHUNK_SECONDS)
            if after is None:
                keep = [low <= word["start"] < high for word in chunk_words]
            else:
                keep = [i > after and word["start"] < high for i, word in enumerate(chunk_words)]
        else:
            keep = [word["start"] < high for word in chunk_words]
        kept = [i for i, flag in enumerate(keep) if flag]
        words.extend(chunk_words[i] for i in kept)
        glue = ""
        kept = [i for i in kept if text_low <= chunk_words[i]["start"] < text_high]
        if len(kept) < len(chunk_words):
            text, glue = _trim_kept(text, chunk_words, kept)
        if text:
            # A cut inside "well-known" leaves "well-" and "known": no space.
            if glue and joined.endswith(glue):
                joined += text
            else:
                joined = _join_texts([joined, text]) if joined else text
    return {"text": joined, "words": words}


# How far apart two chunks may time the same word.
_SAME_WORD_SECONDS = 0.5


def _copy_of(
    merged: list[dict[str, Any]], chunk_words: list[dict[str, Any]], chunk_start: float
) -> int | None:
    """Index of the later chunk's copy of the last word kept so far.

    A copy has the same text and is timed within _SAME_WORD_SECONDS of it.
    The later chunk heard everything from chunk_start on, so the kept words
    before the last one must show up, in order, right before the copy, as
    far back as chunk_start + _SAME_WORD_SECONDS. Otherwise the candidate
    is another instance of a common word ("the the", or a "the" said just
    before when the later chunk missed the real copy), and starting after
    it would repeat or drop words. Kept words from chunk_start on that are
    missing before the copy are taken as clipped or misheard at the later
    chunk's start, so the candidate is rejected when one of them shows up
    after it instead. Of the copies that pass, the one whose run of matching
    words before it is longest wins, then the one timed closest; with none,
    the caller goes by the cut.
    """
    if not merged or not merged[-1]["word"]:
        return None
    word = merged[-1]
    reach, first = _copies_after(merged, chunk_words, chunk_start)
    best = None
    for i, other in enumerate(chunk_words):
        distance = abs(other["start"] - word["start"])
        if distance > _SAME_WORD_SECONDS or not _same(other, word):
            continue
        run = 1
        while run <= i and run < len(merged) and _same(chunk_words[i - run], merged[-1 - run]):
            run += 1
        if run < len(merged) and merged[-1 - run]["start"] >= chunk_start + _SAME_WORD_SECONDS:
            continue
        unmatched = len(merged) - run
        if unmatched > first and reach[unmatched - 1 - first] > i:
            continue
        if best is None or (run, -distance) > best[0]:
            best = ((run, -distance), i)
    return None if best is None else best[1]


def _copies_after(
    merged: list[dict[str, Any]], chunk_words: list[dict[str, Any]], chunk_start: float
) -> tuple[list[int], int]:
    """For the kept words from chunk_start on, before the last one.

    Returns first, the index in merged where they begin, and reach, where
    reach[j - first] is the highest index in chunk_words that holds a copy
    (same text, timed within _SAME_WORD_SECONDS) of any of merged[first..j],
    or -1. A candidate at i is an earlier instance when one of the kept words
    missing before it has a copy after it, that is when reach > i.
    """
    first = len(merged) - 1
    while first > 0 and merged[first - 1]["start"] >= chunk_start:
        first -= 1
    reach: list[int] = []
    highest = -1
    for kept in merged[first:-1]:
        for index in range(len(chunk_words) - 1, highest, -1):
            other = chunk_words[index]
            if abs(other["start"] - kept["start"]) <= _SAME_WORD_SECONDS and _same(other, kept):
                highest = index
                break
        reach.append(highest)
    return reach, first


def _same(one: dict[str, Any], other: dict[str, Any]) -> bool:
    return bool(one["word"]) and _norm(one["word"]) == _norm(other["word"])


def _trim_text(
    text: str, chunk_words: list[dict[str, Any]], low: float, high: float
) -> str:
    """A chunk's text without the words that start before low or from high on."""
    kept = [i for i, word in enumerate(chunk_words) if low <= word["start"] < high]
    return _trim_kept(text, chunk_words, kept)[0]


def _trim_kept(
    text: str, chunk_words: list[dict[str, Any]], kept: list[int]
) -> tuple[str, str]:
    """A chunk's text cut down to the words at the indexes in kept.

    The words are found in order in the text, and only the stretch before
    the first kept word and after the last kept word is cut, so punctuation
    and spacing in between stay as Whisper wrote them. Punctuation stuck to
    a kept word ("$1,000", "fact.") stays with it. When the words can't be
    found in order, the kept words joined by spaces stand in for the text.

    Also returns what stood between the first kept word and the word before
    it when that holds no space ("-" in "well-known"), else "".
    """
    if not kept:
        return "", ""
    spans: list[tuple[int, int]] = []
    cursor = 0
    for word in chunk_words:
        if not word["word"]:
            spans.append((cursor, cursor))
            continue
        found = text.find(word["word"], cursor)
        if found < 0:
            return " ".join(chunk_words[i]["word"] for i in kept), ""
        spans.append((found, found + len(word["word"])))
        cursor = found + len(word["word"])
    first, final = kept[0], kept[-1]
    start, glue = 0, ""
    if first:
        left, right = spans[first - 1][1], spans[first][0]
        start = _gap_cut(text, left, right)
        if start == right:
            glue = text[left:right]
    end = len(text)
    if final < len(chunk_words) - 1:
        end = _gap_cut(text, spans[final][1], spans[final + 1][0])
    return text[start:end].strip(), glue


def _gap_cut(text: str, left: int, right: int) -> int:
    """Where to cut the text between two words that go to different chunks.

    The cut is at the last space in between, so what sits before it (a
    comma, " —") stays with the earlier word and what sits after it (an
    opening quote) with the later one. With no space in between
    ("well-known"), all of it stays with the earlier word. Either way the
    earlier and the later chunk cut at the same place, so nothing in the
    gap is lost or written twice.
    """
    for index in range(right - 1, left - 1, -1):
        if text[index].isspace():
            return index
    return right


def _unspaced(char: str) -> bool:
    """True for Chinese and Japanese characters, written without spaces."""
    return unicodedata.east_asian_width(char) in ("W", "F") and not (
        unicodedata.name(char, "").startswith("HANGUL")
    )


def _join_texts(texts: list[str]) -> str:
    """Join chunk texts with a space, except between two unspaced characters."""
    joined = ""
    for text in texts:
        if joined and not (_unspaced(joined[-1]) and _unspaced(text[0])):
            joined += " "
        joined += text
    return joined


def _openai_whisper(audio: Path, cache: DiskCache | None = None) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="vfc-chunks-") as tmp:
        full = Path(tmp) / "audio.wav"
        # Always re-encode, even WAV input, so chunk sizes are predictable.
        run_tool(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-i",
                ffmpeg_input(audio),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(full),
            ]
        )
        chunks = _write_chunks(full, Path(tmp)) if full.exists() else []
        if not chunks:
            raise SystemExit("ffmpeg did not produce any audio to transcribe.")
        results = []
        for index, chunk in enumerate(chunks):
            offset = index * CHUNK_SECONDS
            payload = _cached_whisper_request(chunk, cache)
            text = (payload.get("text") or "").strip()
            raw_words = payload.get("words")
            timed = [
                _timed_word(word, offset)
                for word in (raw_words if isinstance(raw_words, list) else [])
            ]
            results.append((text, [word for word in timed if word is not None]))
    return _merge_chunks(results)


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


def timed_words(transcript: Any) -> Any:
    """The transcript with words whose times are not finite numbers left out.

    A cached transcript is read with json.loads, which turns a bare NaN or
    Infinity into a float. Its words get the same check as the API's.
    """
    if not isinstance(transcript, dict) or not isinstance(transcript.get("words"), list):
        return transcript
    timed = [_timed_word(word, 0) for word in transcript["words"]]
    return {**transcript, "words": [word for word in timed if word is not None]}


def _cached_whisper_request(chunk: Path, cache: DiskCache | None) -> dict[str, Any]:
    """_whisper_request(), with each reply kept in the cache as it arrives.

    When a later chunk fails, say on HTTP 429, a rerun uploads only the
    chunks not yet transcribed. The key holds the model and a hash of the
    chunk's bytes, so a changed audio file or model never reuses a reply.
    """
    if cache is None:
        return _whisper_request(chunk)
    digest = hashlib.sha256(chunk.read_bytes()).hexdigest()
    key = f"{WHISPER_MODEL}\n{digest}"
    payload = cache.get("whisper-chunk", key)
    if _readable_chunk(payload):
        return payload
    payload = _whisper_request(chunk)
    cache.set("whisper-chunk", key, payload)
    return payload


def _readable_chunk(value: Any) -> bool:
    """Whether a cached Whisper reply has the shape the API sends.

    That is a dict with a "text" string, a "words" list of word objects, or
    both. A reply like {"text": 5}, from a hand edit or another tool's file,
    ended the run with AttributeError, and one like {"words": "x"} or
    {"segments": 3} left that ten minutes out of the transcript. Such an
    entry counts as missing, so the chunk is uploaded again and the new
    reply takes its place.
    """
    if not isinstance(value, dict):
        return False
    text = value.get("text")
    words = value.get("words")
    if text is not None and not isinstance(text, str):
        return False
    if words is not None and not isinstance(words, list):
        return False
    if isinstance(words, list) and not all(isinstance(word, dict) for word in words):
        return False
    return isinstance(text, str) or isinstance(words, list)


def _whisper_request(chunk: Path) -> dict[str, Any]:
    boundary = uuid.uuid4().hex
    file_bytes = chunk.read_bytes()
    parts = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="model"\r\n\r\n',
        f"{WHISPER_MODEL}\r\n".encode(),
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
            "Authorization": f"Bearer {env_key('OPENAI_API_KEY')}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    # A bad key, a rate limit, a dropped connection or a reply that is not
    # JSON ends the run with one line naming the service, not a traceback.
    def send() -> Any:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode())

    try:
        payload = with_retries(send)
    except NETWORK_ERRORS as exc:
        raise service_error(WHISPER_SERVICE, exc, "OPENAI_API_KEY") from exc
    if not isinstance(payload, dict):
        raise ServiceError(
            f"The {WHISPER_SERVICE} request failed: the reply was not a JSON object"
        )
    return payload


def _faster_whisper(audio: Path) -> dict[str, Any]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        # vfc is installed from its source folder, so the extra's own name
        # would send pip to PyPI. Naming the package works from anywhere.
        raise SystemExit(
            "OPENAI_API_KEY is unset and faster-whisper is not installed. "
            f"Install it with: pip install '{FASTER_WHISPER_REQUIREMENT}'"
        ) from exc
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(audio), word_timestamps=True)
    words = []
    texts = []
    for segment in segments:
        text = segment.text.strip()
        if text:
            texts.append(text)
        for word in segment.words or []:
            # Unlike the API's words, these times were taken as they came,
            # so a NaN or infinite one reached the claims and the reports.
            timed = _timed_word({"word": word.word, "start": word.start, "end": word.end}, 0)
            if timed is not None:
                words.append(timed)
    # Joined like the API's chunks: no space between two Chinese or
    # Japanese sentences, where a quote copied across them has none.
    return {"text": _join_texts(texts), "words": words}


def folder_input_message(source: str) -> str:
    return f"{show_path(source)} is a folder, not a video or audio file"


def prepare_audio(source: str, work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    url = normalize_url(source)
    if url:
        return download_audio(url, work)
    path = Path(source)
    if not path.exists():
        raise SystemExit(f"file not found: {show_path(source)}")
    # ffmpeg would fail on a folder with an error of its own, and one named
    # like "talk.wav" would go to Whisper as it is.
    if path.is_dir():
        raise SystemExit(folder_input_message(source))
    # A .wav is used as it is, unless its name holds a colon: faster-whisper
    # (PyAV) would read "talk: a.wav" as a protocol and fail with "Protocol
    # not found", so it is copied through ffmpeg, which gets a file: prefix.
    if path.suffix.lower() == ".wav" and ":" not in str(path):
        return path
    dest = work / "audio.wav"
    extract_audio(path, dest)
    return dest


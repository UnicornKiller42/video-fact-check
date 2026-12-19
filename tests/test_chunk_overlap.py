"""Whisper chunks overlap, and the overlap's words are kept once."""

import math
import shutil
import subprocess
import wave
from pathlib import Path

import pytest

import vfc.pipeline as pipeline_mod
import vfc.transcribe as transcribe_mod
from vfc.pipeline import estimate_calls

RATE = 100  # frames a second; small files, same arithmetic as 16 kHz


def _wav(path: Path, seconds: int) -> Path:
    """A WAV whose frame for second s holds the value s, so cuts can be read back."""
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(b"".join(s.to_bytes(2, "little") * RATE for s in range(seconds)))
    return path


def _first_second_and_length(chunk: Path) -> tuple[int, float]:
    with wave.open(str(chunk), "rb") as src:
        first = int.from_bytes(src.readframes(1), "little")
        return first, src.getnframes() / src.getframerate()


def test_chunks_start_every_ten_minutes_and_run_two_seconds_on(tmp_path):
    audio = _wav(tmp_path / "audio.wav", 1250)
    chunks = transcribe_mod._write_chunks(audio, tmp_path)
    assert [_first_second_and_length(c) for c in chunks] == [
        (0, 602.0),
        (600, 602.0),
        (1200, 50.0),
    ]


def _estimate(seconds: float) -> int | str:
    return estimate_calls(
        transcript_cached=False,
        max_claims=1,
        use_api_transcription=True,
        audio_seconds=seconds,
    )["transcription_api"]


@pytest.mark.parametrize(
    ("seconds", "count"),
    [(1, 1), (599, 1), (600, 1), (602, 1), (603, 2), (1200, 2), (1201, 2), (1203, 3), (3599, 6)],
)
def test_chunk_count_matches_the_dry_run_estimate(tmp_path, seconds, count):
    audio = _wav(tmp_path / "audio.wav", seconds)
    chunks = transcribe_mod._write_chunks(audio, tmp_path)
    assert len(chunks) == _estimate(seconds) == count


@pytest.mark.parametrize(("seconds", "count"), [(600.0001, 1), (601.9, 1), (602.5, 2)])
def test_dry_run_estimate_leaves_out_a_chunk_with_nothing_new(seconds, count):
    assert _estimate(seconds) == count


@pytest.mark.parametrize(("past", "count"), [(0.0001, 1), (1.9, 1), (2.5, 2)])
def test_audio_ending_in_the_overlap_gets_no_chunk_of_its_own(
    monkeypatch, tmp_path, past, count
):
    # The same cut as 600.0001, 601.9 and 602.5 seconds, with ten-second
    # chunks so the file stays small. 10 kHz is fine enough for 0.0001 s.
    monkeypatch.setattr(transcribe_mod, "CHUNK_SECONDS", 10)
    monkeypatch.setattr(pipeline_mod, "CHUNK_SECONDS", 10)
    rate = 10_000
    frames = round((10 + past) * rate)
    audio = tmp_path / "audio.wav"
    with wave.open(str(audio), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\0\0" * frames)
    chunks = transcribe_mod._write_chunks(audio, tmp_path)
    assert len(chunks) == _estimate(frames / rate) == count
    # Every frame is in some chunk, and no chunk is a sliver.
    with wave.open(str(chunks[-1]), "rb") as src:
        assert (count - 1) * 10 * rate + src.getnframes() == frames
        assert src.getnframes() > 2 * rate


def _word(word, start, end):
    return {"word": word, "start": start, "end": end}


def test_word_across_the_boundary_is_kept_whole_and_once():
    # "astronauts" runs from 599.5 to 600.4. The first chunk hears all of
    # it; the second hears only its tail, "nauts".
    first = (
        "Twelve astronauts landed on",
        [
            _word("Twelve", 598.9, 599.4),
            _word("astronauts", 599.5, 600.4),
            _word("landed", 600.5, 600.9),
            _word("on", 601.2, 601.4),
        ],
    )
    second = (
        "nauts landed on the Moon.",
        [
            _word("nauts", 600.0, 600.4),
            _word("landed", 600.5, 600.9),
            _word("on", 601.2, 601.4),
            _word("the", 601.5, 601.6),
            _word("Moon", 601.7, 602.0),
        ],
    )
    merged = transcribe_mod._merge_chunks([first, second])
    assert [w["word"] for w in merged["words"]] == [
        "Twelve",
        "astronauts",
        "landed",
        "on",
        "the",
        "Moon",
    ]
    # Punctuation in Whisper's text survives the trim.
    assert merged["text"] == "Twelve astronauts landed on the Moon."


def test_text_without_spaces_is_trimmed_in_place():
    # "着陸" is said across the boundary; the second chunk hears only "陸".
    first = (
        "月に着陸した。",
        [_word("月に", 599.0, 599.6), _word("着陸", 600.2, 600.9), _word("した", 601.6, 601.9)],
    )
    second = ("陸した。", [_word("陸", 600.2, 600.6), _word("した", 601.6, 601.9)])
    merged = transcribe_mod._merge_chunks([first, second])
    assert [w["word"] for w in merged["words"]] == ["月に", "着陸", "した"]
    assert merged["text"] == "月に着陸した。"


def test_punctuation_survives_when_nothing_is_dropped():
    text = "It cost $1,000 - a well-known fact."
    chunk_words = [
        _word("It", 1.0, 1.1),
        _word("cost", 1.2, 1.4),
        _word("$1,000", 1.5, 2.0),
        _word("a", 2.2, 2.3),
        _word("well-known", 2.4, 2.9),
        _word("fact", 3.0, 3.4),
    ]
    assert transcribe_mod._trim_text(text, chunk_words, -math.inf, math.inf) == text
    # Dropping the first word cuts only that word.
    assert (
        transcribe_mod._trim_text(text, chunk_words, 1.1, math.inf)
        == "cost $1,000 - a well-known fact."
    )


def test_punctuation_next_to_a_trimmed_word_stays_with_its_own_word():
    # Whisper's words leave out the "$" and the sentence's punctuation.
    text = "Sold for $1,000. Then, they left."
    chunk_words = [
        _word("Sold", 1.0, 1.2),
        _word("for", 1.3, 1.4),
        _word("1,000", 1.5, 2.0),
        _word("Then", 2.2, 2.4),
        _word("they", 2.5, 2.6),
        _word("left", 2.7, 2.9),
    ]
    assert transcribe_mod._trim_text(text, chunk_words, 1.45, 2.45) == "$1,000. Then,"


def test_words_not_found_in_the_text_fall_back_to_the_kept_words():
    text = "twelve astronauts"
    chunk_words = [_word("Twelve", 599.0, 599.4), _word("astronauts", 601.5, 602.0)]
    assert transcribe_mod._trim_text(text, chunk_words, 601.0, math.inf) == "astronauts"
    assert transcribe_mod._trim_text(text, chunk_words, -math.inf, 601.0) == "Twelve"


def test_a_single_chunk_is_left_as_whisper_returned_it():
    merged = transcribe_mod._merge_chunks(
        [("Hello, world.", [_word("Hello", 0.0, 0.4), _word("world", 0.5, 0.9)])]
    )
    assert merged == {
        "text": "Hello, world.",
        "words": [_word("Hello", 0.0, 0.4), _word("world", 0.5, 0.9)],
    }


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_real_ffmpeg_output_is_cut_into_overlapping_chunks(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(transcribe_mod, "CHUNK_SECONDS", 3)
    source = tmp_path / "clip.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=7", str(source)],
        check=True,
        capture_output=True,
    )
    lengths = []

    def fake_request(chunk):
        with wave.open(str(chunk), "rb") as src:
            assert src.getframerate() == 16000
            lengths.append(round(src.getnframes() / 16000, 2))
        return {"text": "", "words": []}

    monkeypatch.setattr(transcribe_mod, "_whisper_request", fake_request)
    transcribe_mod.transcribe(source)
    # 7 s ends within the 2 s overlap of the second chunk, so no third.
    assert lengths == [5.0, 4.0]

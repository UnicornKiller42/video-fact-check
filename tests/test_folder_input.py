from pathlib import Path

import pytest

import vfc.transcribe as transcribe_mod


# A folder was taken for a media file: ffmpeg failed on it with its own
# error, and a folder named like "talk.wav" went straight to Whisper.
@pytest.mark.parametrize("name", ["videos", "talk.wav"])
def test_a_folder_input_is_refused_in_one_line(tmp_path, monkeypatch, name):
    folder = tmp_path / name
    folder.mkdir()
    called = []
    monkeypatch.setattr(transcribe_mod, "extract_audio", lambda *a: called.append(a))
    with pytest.raises(SystemExit) as exc:
        transcribe_mod.prepare_audio(str(folder), tmp_path / "work")
    assert str(exc.value) == f"{folder} is a folder, not a video or audio file"
    assert called == []


def test_a_file_input_still_goes_to_ffmpeg(tmp_path, monkeypatch):
    media = tmp_path / "talk.mp4"
    media.write_bytes(b"x")
    called = []
    monkeypatch.setattr(transcribe_mod, "extract_audio", lambda *a: called.append(a))
    out = transcribe_mod.prepare_audio(str(media), tmp_path / "work")
    assert out == tmp_path / "work" / "audio.wav"
    assert len(called) == 1


def test_a_dry_run_refuses_a_folder_like_a_real_run(tmp_path, monkeypatch, capsys):
    from vfc.cli import main

    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    folder = tmp_path / "videos"
    folder.mkdir()
    with pytest.raises(SystemExit) as exc:
        main([str(folder), "--dry-run", "--cache", str(tmp_path / "cache")])
    assert str(exc.value) == f"{folder} is a folder, not a video or audio file"
    assert "Estimated" not in capsys.readouterr().out

import subprocess

import pytest

import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod


@pytest.fixture(autouse=True)
def search_key(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")


def _fake_ffprobe(monkeypatch, stdout, calls):
    def fake_run(cmd, check, capture_output, stdin=None):
        calls.append(cmd)
        assert cmd[0] == "ffprobe"
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr=b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)


def _dry_run(source, tmp_path):
    return pipeline.run(
        source,
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=2,
        dry_run=True,
    )


def test_media_duration_reads_ffprobe_output(monkeypatch, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video")
    calls = []
    _fake_ffprobe(monkeypatch, b"2700.042000\n", calls)
    assert transcribe_mod.media_duration(clip) == pytest.approx(2700.042)
    (cmd,) = calls
    assert cmd[-1] == str(clip)


def test_media_duration_is_none_when_ffprobe_has_no_answer(monkeypatch, tmp_path):
    clip = tmp_path / "talk.mp4"
    clip.write_text("video")
    _fake_ffprobe(monkeypatch, b"N/A\n", [])
    assert transcribe_mod.media_duration(clip) is None

    def missing(cmd, check, capture_output, stdin=None):
        raise FileNotFoundError(2, "No such file or directory", cmd[0])

    monkeypatch.setattr(transcribe_mod.subprocess, "run", missing)
    assert transcribe_mod.media_duration(clip) is None


@pytest.mark.parametrize(
    "seconds, expected",
    [(45 * 60, 5), (600, 1), (601, 1), (603, 2), (30, 1)],
)
def test_dry_run_counts_one_api_call_per_ten_minute_chunk(
    monkeypatch, tmp_path, capsys, seconds, expected
):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    clip = tmp_path / "talk.mp4"
    clip.write_text("video")
    _fake_ffprobe(monkeypatch, f"{seconds}.0\n".encode(), [])
    result = _dry_run(str(clip), tmp_path)
    assert result["estimates"]["transcription_api"] == expected
    assert f"transcription_api: {expected}" in capsys.readouterr().out


def test_dry_run_for_a_url_says_calls_scale_with_length(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    def no_tools(cmd, check, capture_output, stdin=None):
        raise AssertionError(f"dry run should not run {cmd[0]} for a URL")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", no_tools)
    result = _dry_run("https://youtu.be/abc", tmp_path)
    assert result["estimates"]["transcription_api"] == "1 call per 10 minutes of audio"
    assert "transcription_api: 1 call per 10 minutes of audio" in capsys.readouterr().out


def test_dry_run_with_local_whisper_makes_no_api_calls(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def no_tools(cmd, check, capture_output, stdin=None):
        raise AssertionError("local transcription needs no duration probe")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", no_tools)
    clip = tmp_path / "talk.mp4"
    clip.write_text("video")
    estimates = _dry_run(str(clip), tmp_path)["estimates"]
    assert estimates["transcription_api"] == 0
    assert estimates["transcription_local"] == 1


def test_file_name_starting_with_a_dash_is_not_read_as_an_ffprobe_option(
    monkeypatch, tmp_path
):
    # ffprobe takes a bare argument that starts with "-" as an option, so a
    # clip named "-report" would make it write a log file instead of probing.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "-report").write_text("video")

    def fake_run(cmd, check, capture_output, stdin=None):
        args = iter(cmd[1:])
        inputs = []
        for arg in args:
            if arg == "-i":
                inputs.append(next(args))
            elif arg in {"-v", "-show_entries", "-of"}:
                next(args)
            elif arg.startswith("-"):
                message = f"Unrecognized option '{arg}'".encode()
                raise subprocess.CalledProcessError(1, cmd, b"", message)
            else:
                inputs.append(arg)
        assert inputs == ["-report"]
        return subprocess.CompletedProcess(cmd, 0, stdout=b"1200.0\n", stderr=b"")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    assert transcribe_mod.media_duration(transcribe_mod.Path("-report")) == 1200.0

"""A leading ~ in --cache, -o and the input file means the home folder."""

import json
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


@pytest.fixture
def home(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(work)
    return home


def _fake_pipeline(monkeypatch, seen):
    transcript = json.loads(FIXTURE.read_text())

    def prepare(source, work):
        seen.append(source)
        return Path(source)

    monkeypatch.setattr(pipeline, "prepare_audio", prepare)
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", lambda *args: '{"claims": []}')
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])


def test_tilde_paths_land_in_home(monkeypatch, home):
    seen = []
    _fake_pipeline(monkeypatch, seen)
    (home / "talk.mp3").write_text("audio")
    cli.main(["~/talk.mp3", "-o", "~/out", "--cache", "~/cache"])
    assert (home / "out" / "report.json").exists()
    assert (home / "cache").is_dir()
    assert seen == [str(home / "talk.mp3")]
    assert not (Path.cwd() / "~").exists()


def test_tilde_long_option_names(monkeypatch, home):
    _fake_pipeline(monkeypatch, [])
    (home / "talk.mp3").write_text("audio")
    cli.main(["~/talk.mp3", "--output", "~/o2", "--cache", "~/c2"])
    assert (home / "o2" / "report.md").exists()
    assert (home / "c2").is_dir()
    assert not (Path.cwd() / "~").exists()


def test_dry_run_finds_tilde_input(monkeypatch, home, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    (home / "talk.mp3").write_text("audio")
    cli.main(["~/talk.mp3", "--dry-run", "--cache", "~/cache"])
    assert "file not found" not in capsys.readouterr().out
    assert (home / "cache").is_dir()
    assert not (Path.cwd() / "~").exists()


def test_only_tilde_is_expanded_not_env_vars(monkeypatch, home):
    _fake_pipeline(monkeypatch, [])
    monkeypatch.setenv("VFC_TEST_DIR", str(home / "never"))
    (home / "talk.mp3").write_text("audio")
    cli.main(["~/talk.mp3", "-o", "$VFC_TEST_DIR/out", "--cache", "~/cache"])
    assert (Path.cwd() / "$VFC_TEST_DIR" / "out" / "report.json").exists()
    assert not (home / "never").exists()


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/~user/talk.mp4",
        "HTTPS://example.com/~/talk.mp4",
        "youtu.be/~abc",
    ],
)
def test_url_input_is_not_touched(monkeypatch, home, url):
    seen = []
    _fake_pipeline(monkeypatch, seen)
    cli.main([url, "-o", "~/out", "--cache", "~/cache"])
    assert seen and "~" in seen[0]
    assert str(home) not in seen[0]

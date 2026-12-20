import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline

KEYS = (
    "TAVILY_API_KEY",
    "BRAVE_API_KEY",
    "BRAVE_SEARCH_API_KEY",
    "VFC_ALLOW_DDG",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
)


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)


def _fail(*args, **kwargs):
    raise AssertionError("a dry run must not call this")


def test_dry_run_without_any_key_prints_the_whole_estimate(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(pipeline, "complete", _fail)
    monkeypatch.setattr(pipeline, "search", _fail)
    monkeypatch.setattr(pipeline, "prepare_audio", _fail)
    cli.main(["https://youtu.be/abc", "--dry-run", "--cache", str(tmp_path / "c")])
    out = capsys.readouterr().out
    assert "verdict_llm: 8" in out
    assert "search backend: (not available: No search key is set." in out
    assert "claim model: (needs OPENAI_API_KEY or ANTHROPIC_API_KEY)" in out


def test_dry_run_names_the_missing_key_of_a_chosen_backend(tmp_path, capsys):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    cli.main(
        [str(clip), "--dry-run", "--search", "brave", "--cache", str(tmp_path / "c")]
    )
    assert "search backend: (not available: BRAVE_API_KEY is not set.)" in capsys.readouterr().out


def test_real_run_still_stops_early_without_a_search_key(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unused")
    monkeypatch.setattr(pipeline, "prepare_audio", _fail)
    with pytest.raises(SystemExit) as info:
        cli.main(["https://youtu.be/abc", "--cache", str(tmp_path / "c"), "-o", str(tmp_path / "o")])
    assert str(info.value.code).startswith("No search key is set.")

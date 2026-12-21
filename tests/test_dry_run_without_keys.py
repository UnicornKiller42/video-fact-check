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
    assert (
        "search backend: (not available: --search brave needs BRAVE_API_KEY "
        "or BRAVE_SEARCH_API_KEY; neither is set.)"
    ) in capsys.readouterr().out


def test_dry_run_names_the_missing_tavily_key(tmp_path, capsys):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    cli.main(
        [str(clip), "--dry-run", "--search", "tavily", "--cache", str(tmp_path / "c")]
    )
    out = capsys.readouterr().out
    assert "search backend: (not available: --search tavily needs TAVILY_API_KEY, which is not set.)" in out


def test_real_run_with_brave_and_no_key_names_both_key_names(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unused")
    monkeypatch.setattr(pipeline, "prepare_audio", _fail)
    with pytest.raises(SystemExit) as info:
        cli.main(
            ["https://youtu.be/abc", "--search", "brave", "--cache", str(tmp_path / "c"),
             "-o", str(tmp_path / "o")]
        )
    assert "BRAVE_API_KEY or BRAVE_SEARCH_API_KEY" in str(info.value.code)


def test_real_run_still_stops_early_without_a_search_key(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unused")
    monkeypatch.setattr(pipeline, "prepare_audio", _fail)
    with pytest.raises(SystemExit) as info:
        cli.main(["https://youtu.be/abc", "--cache", str(tmp_path / "c"), "-o", str(tmp_path / "o")])
    assert str(info.value.code).startswith("No search key is set.")


def test_no_search_key_message_names_every_key(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unused")
    monkeypatch.setattr(pipeline, "prepare_audio", _fail)
    with pytest.raises(SystemExit) as info:
        cli.main(["https://youtu.be/abc", "--cache", str(tmp_path / "c"), "-o", str(tmp_path / "o")])
    assert "TAVILY_API_KEY, BRAVE_API_KEY or BRAVE_SEARCH_API_KEY" in str(info.value.code)
    cli.main(["https://youtu.be/abc", "--dry-run", "--cache", str(tmp_path / "c")])
    assert "BRAVE_SEARCH_API_KEY" in capsys.readouterr().out

import pytest

import vfc.cli as cli

KEYS = ("TAVILY_API_KEY", "BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")


def test_dry_run_with_a_model_and_no_key_names_the_missing_key(tmp_path, capsys):
    cli.main(["https://youtu.be/abc", "--dry-run", "--model", "gpt-6-luna", "--cache", str(tmp_path / "c")])
    out = capsys.readouterr().out
    assert "claim model: gpt-6-luna (needs OPENAI_API_KEY or ANTHROPIC_API_KEY)" in out


def test_dry_run_with_a_model_and_a_key_shows_the_model_alone(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    cli.main(["https://youtu.be/abc", "--dry-run", "--model", "claude-x", "--cache", str(tmp_path / "c")])
    assert "  claim model: claude-x\n" in capsys.readouterr().out

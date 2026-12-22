"""A --model name with an escape code or bidi control is shown as text."""

import pytest

import vfc.cli as cli

KEYS = ("TAVILY_API_KEY", "BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")


@pytest.mark.parametrize("key", [None, "ANTHROPIC_API_KEY"])
def test_dry_run_shows_controls_in_the_model_name(monkeypatch, tmp_path, capsys, key):
    # `--model "$MODEL"` from a script or config: the dry run echoed the
    # name raw, so "\x1b[2J" cleared the terminal and U+202E reversed the
    # rest of the line, as an -o path or an error message no longer can.
    if key:
        monkeypatch.setenv(key, "k")
    model = "gpt\x1b[2J‮x"
    cli.main(["https://youtu.be/abc", "--dry-run", "--model", model, "--cache", str(tmp_path / "c")])
    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert "‮" not in out
    assert "claim model: gpt[U+001B][2J[U+202E]x" in out


def test_dry_run_shows_tabs_and_line_breaks_in_the_model_name(tmp_path, capsys):
    # A name read from a file or a variable can end in a line break or hold
    # a tab; printed raw, the line after "claim model:" could pass for a
    # line of the dry run's own.
    model = "gpt\tx\ny\rz"
    cli.main(["https://youtu.be/abc", "--dry-run", "--model", model, "--cache", str(tmp_path / "c")])
    out = capsys.readouterr().out
    assert "claim model: gpt[U+0009]x[U+000A]y[U+000D]z (needs OPENAI_API_KEY or ANTHROPIC_API_KEY)\n" in out

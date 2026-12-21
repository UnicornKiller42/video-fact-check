import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline


@pytest.fixture(autouse=True)
def no_model_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def _fail(*args, **kwargs):
    raise AssertionError("the run should have stopped before this")


@pytest.mark.parametrize(
    ("provider", "other", "missing"),
    [("anthropic", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"), ("openai", "ANTHROPIC_API_KEY", "OPENAI_API_KEY")],
)
def test_chosen_provider_without_its_key_stops_before_transcribing(
    monkeypatch, tmp_path, provider, other, missing
):
    # The other provider's key is set, so only the chosen one is missing.
    monkeypatch.setenv(other, "test-key")
    monkeypatch.setattr(pipeline, "prepare_audio", _fail)
    monkeypatch.setattr(pipeline, "transcribe", _fail)
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    with pytest.raises(SystemExit) as info:
        cli.main(
            [str(clip), "--provider", provider, "-o", str(tmp_path / "o"), "--cache", str(tmp_path / "c")]
        )
    message = str(info.value.code)
    assert message.startswith(f"--provider {provider} needs {missing}")
    assert "\n" not in message


def test_chosen_provider_with_its_key_is_used(monkeypatch):
    from vfc.llm import resolve_provider

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    assert resolve_provider("anthropic") == "anthropic"


def test_dry_run_with_a_chosen_provider_still_needs_no_key(tmp_path, capsys):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    cli.main([str(clip), "--dry-run", "--provider", "anthropic", "--cache", str(tmp_path / "c")])
    assert "claim model: claude-haiku-5-5 (needs ANTHROPIC_API_KEY)" in capsys.readouterr().out

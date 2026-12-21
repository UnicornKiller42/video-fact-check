from vfc.cli import build_parser
from vfc.llm import default_model


def _help() -> str:
    return " ".join(build_parser().format_help().split())


def test_help_names_the_cache_default():
    assert "(default: .vfc-cache)" in _help()


def test_help_names_the_default_models():
    text = _help()
    assert default_model("openai") in text
    assert default_model("anthropic") in text

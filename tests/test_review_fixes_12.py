"""Review of patches 24 and 25.

24: a verdict cut off at the model's output limit ended the whole run, after
the transcription, the claim list and the other verdicts were paid for, with
"Try a shorter video", which does not help: a verdict request holds one
claim and its pages, not the video. That claim is now unverifiable and says
why, and the reply is not cached, so a rerun asks again. A cut-off claim
list still ends the run.

25: a broken list of keyed objects raised a parse error even when it was
only the format shown before the real {"claims": [...]} object, so the
claims after it were lost.
"""

import json
from pathlib import Path

import pytest

import vfc.cli as cli
import vfc.llm as llm
import vfc.pipeline as pipeline
from vfc.cache import DiskCache
from vfc.claims import ClaimsParseError, parse_claims

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "NASA landed twelve astronauts on the Moon in 1969.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}
PASSAGES = [{"url": "https://example.test/a", "title": "A", "text": "page text"}]


def _openai_replies(monkeypatch, replies):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    sent = []

    def fake_post(url, payload, headers):
        sent.append(payload)
        finish_reason, content = replies.pop(0)
        return {"choices": [{"finish_reason": finish_reason, "message": {"content": content}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    return sent


def _anthropic_reply(monkeypatch, stop_reason, text):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    body = {"stop_reason": stop_reason, "content": [{"type": "text", "text": text}]}
    monkeypatch.setattr(llm, "_post", lambda url, payload, headers: body)


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_cut_off_verdict_is_unverifiable_and_not_cached(monkeypatch, tmp_path, provider):
    cut = '{"verdict": "contradicted", "confid'
    if provider == "openai":
        sent = _openai_replies(monkeypatch, [("length", cut), ("length", cut)])
    else:
        _anthropic_reply(monkeypatch, "max_tokens", cut)
    cache = DiskCache(tmp_path)
    verdict = pipeline.judge_claim(provider, "m", "A claim.", PASSAGES, cache)
    assert verdict == {
        "verdict": "unverifiable",
        "confidence": 0.0,
        "reasoning": pipeline.CUT_OFF_REASONING,
        "evidence": [],
    }
    assert "cut off" in verdict["reasoning"]
    assert not list(tmp_path.glob("llm/**/*.json"))
    pipeline.judge_claim(provider, "m", "A claim.", PASSAGES, cache)
    if provider == "openai":
        assert len(sent) == 2


def test_cut_off_verdict_does_not_end_the_run(monkeypatch, tmp_path):
    claims = json.dumps({"claims": [CLAIM]})
    _openai_replies(monkeypatch, [("stop", claims), ("length", '{"verdict": "supp')])
    transcript = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: [{"url": "https://example.test/a", "title": "A"}]
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "NASA landed on the Moon.")
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    out = tmp_path / "out"
    cli.main(
        [str(source), "-o", str(out), "--cache", str(tmp_path / "cache"),
         "--provider", "openai", "--search", "duckduckgo"]
    )
    report = json.loads((out / "report.json").read_text())
    (claim,) = report["claims"]
    assert (claim["verdict"], claim["confidence"]) == ("unverifiable", 0.0)
    assert claim["reasoning"] == pipeline.CUT_OFF_REASONING


def test_cut_off_claim_list_still_ends_the_run(monkeypatch):
    _openai_replies(monkeypatch, [("length", json.dumps([CLAIM])[:40])])
    with pytest.raises(llm.ServiceError) as info:
        llm.complete("openai", "m", "sys", "user")
    assert isinstance(info.value, llm.CutOffError)
    assert "Try a shorter video" in str(info.value)


@pytest.mark.parametrize(
    "example",
    [
        'I will use the format [{"text": "...", "transcript_span": "...", ...}].\n',
        'Format: [{"text": "claim", "start": 0.0, …}]\n\n',
    ],
)
def test_broken_list_shown_as_format_before_the_claims(example):
    transcript = json.loads(FIXTURE.read_text())
    raw = example + json.dumps({"claims": [CLAIM]})
    assert [c.text for c in parse_claims(raw, transcript)] == [CLAIM["text"]]


@pytest.mark.parametrize(
    "raw",
    [
        "[" + json.dumps(CLAIM) + ', {"text": "B", "quo',
        "Here are the claims:\n[" + json.dumps(CLAIM) + ' {"text": "B"}]',
        "[" + json.dumps(CLAIM) + ', {"text": "B", "x": {"claims": [1]}, ...',
    ],
)
def test_broken_list_without_a_claims_object_is_still_a_parse_error(raw):
    transcript = json.loads(FIXTURE.read_text())
    with pytest.raises(ClaimsParseError):
        parse_claims(raw, transcript)


def test_readme_names_a_cut_off_verdict():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    bullet = readme.split("- **unverifiable** — ", 1)[1].split("\n", 1)[0]
    assert "or was cut off at the model's output limit" in bullet
    assert "a cut-off verdict is not cached, so a rerun asks again" in bullet

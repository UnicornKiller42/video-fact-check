"""A video with no speech costs no model call and says why nothing was checked."""

import json
from pathlib import Path

import pytest

import vfc.pipeline as pipeline
from vfc.report import render_html, render_markdown, summary_line

INVENTED = {
    "claims": [
        {"text": "The Moon is made of cheese.", "transcript_span": "the Moon is cheese"}
    ]
}


def _setup(monkeypatch, transcript):
    calls = []

    def fake_complete(provider, model, system, user):
        calls.append(system)
        return json.dumps(INVENTED)

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda *a, **k: [])
    return calls


def _run(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    return pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=3,
        dry_run=False,
        search_choice=None,
    )


@pytest.mark.parametrize(
    "transcript",
    [
        {"text": "", "words": []},
        {"text": "  \n ", "words": []},
        {"text": "", "words": [{"word": " ", "start": 0.0, "end": 0.5}]},
    ],
)
def test_silent_video_makes_no_model_call(monkeypatch, tmp_path, transcript):
    calls = _setup(monkeypatch, transcript)
    report = _run(tmp_path)
    assert calls == []
    assert report["claims"] == []
    # Claims the model made up for an empty transcript are not listed.
    assert report["skipped_claims"] == []
    assert report["no_speech"] is True


def test_silent_video_reports_say_no_speech(monkeypatch, tmp_path):
    _setup(monkeypatch, {"text": "", "words": []})
    report = _run(tmp_path)
    assert summary_line(report) == "No speech found in the audio, so no claims were checked."
    out = tmp_path / "out"
    assert "No speech found in the audio" in (out / "report.md").read_text()
    assert "No speech found in the audio" in (out / "report.html").read_text()
    assert json.loads((out / "report.json").read_text())["no_speech"] is True


def test_video_with_speech_has_no_no_speech_note(monkeypatch, tmp_path):
    transcript = {"text": "Hello there.", "words": [{"word": "Hello", "start": 0, "end": 1}]}
    calls = _setup(monkeypatch, transcript)
    report = _run(tmp_path)
    assert calls == [pipeline.CLAIM_SYSTEM]
    # The key is always there, so a reader of report.json need not guess
    # what a missing one means.
    assert report["no_speech"] is False
    assert json.loads((tmp_path / "out" / "report.json").read_text())["no_speech"] is False
    assert "No speech" not in render_markdown(report)
    assert "No speech" not in render_html(report)


def test_sample_report_has_the_keys_a_run_writes(monkeypatch, tmp_path):
    """examples/sample/report.json, linked from README.md, shows every key."""
    transcript = {"text": "Hello there.", "words": [{"word": "Hello", "start": 0, "end": 1}]}
    _setup(monkeypatch, transcript)
    _run(tmp_path)
    written = json.loads((tmp_path / "out" / "report.json").read_text())
    sample = Path(__file__).resolve().parent.parent / "examples" / "sample" / "report.json"
    assert list(json.loads(sample.read_text())) == list(written)

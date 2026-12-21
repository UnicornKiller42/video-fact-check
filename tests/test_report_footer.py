"""report.md and report.html end with the same note, and it matches the pipeline."""

import html
import json
from pathlib import Path

import vfc.pipeline as pipeline
from vfc.report import FOOTER_LINES, render_html, render_markdown

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"
CLAIM = {
    "text": "Twelve astronauts landed on the Moon.",
    "transcript_span": "landed twelve astronauts on the Moon",
    "start": 1.0,
    "end": 3.0,
}
REPORT = {
    "input": "clip.mp4",
    "claims": [
        {**CLAIM, "verdict": "unverifiable", "confidence": 0.0, "reasoning": "", "evidence": []}
    ],
}


def _html_footer(page: str) -> str:
    inner = page[page.index("<footer>") + len("<footer>") : page.index("</footer>")]
    return " ".join(html.unescape(inner).split())


def test_markdown_and_html_end_with_the_same_note():
    md = render_markdown(REPORT)
    note = " ".join(FOOTER_LINES)
    assert md.rstrip().endswith(note)
    assert _html_footer(render_html(REPORT)) == note


def test_note_does_not_say_an_unquoted_claim_was_not_checked():
    for text in (render_markdown(REPORT), _html_footer(render_html(REPORT))):
        assert "could not be checked" not in text
        assert "no verified source quote is marked unverifiable" in text
        assert "not that it is false" in text


def test_a_judged_claim_without_a_verified_quote_is_marked_unverifiable(monkeypatch, tmp_path):
    # The page is read and the model judges the claim, so it was checked;
    # its only quote is not on the page, and the claim ends up unverifiable.
    transcript = json.loads(FIXTURE.read_text())

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            return json.dumps({"claims": [CLAIM]})
        return json.dumps(
            {
                "verdict": "supported",
                "confidence": 0.9,
                "reasoning": "The page says so.",
                "evidence": [{"url": "https://a.example.test/", "quote": "Not on the page."}],
            }
        )

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: transcript)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(
        pipeline,
        "search",
        lambda q, limit, backend: [{"url": "https://a.example.test/", "title": "a"}],
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: "Twelve astronauts walked on the Moon.")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    clip = tmp_path / "clip.mp4"
    clip.write_text("x")
    report = pipeline.run(
        str(clip),
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
        search_choice="tavily",
    )
    claim = report["claims"][0]
    assert claim["evidence"] == []
    assert claim["verdict"] == "unverifiable"
    md = (tmp_path / "out" / "report.md").read_text()
    page = (tmp_path / "out" / "report.html").read_text()
    assert "No verified source quote." in md and "No verified source quote." in page
    assert md.rstrip().endswith(" ".join(FOOTER_LINES))
    assert _html_footer(page) == " ".join(FOOTER_LINES)

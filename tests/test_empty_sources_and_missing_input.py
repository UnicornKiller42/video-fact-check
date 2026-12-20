import pytest

import vfc.pipeline as pipeline
from vfc.cli import main
from vfc.report import render_html, render_markdown


def _report(evidence):
    return {
        "input": "talk.mp4",
        "claims": [
            {
                "text": "The bridge opened in 1932.",
                "start": 3.0,
                "end": 5.0,
                "transcript_span": "the bridge opened in 1932",
                "verdict": "unverifiable",
                "confidence": 0.2,
                "reasoning": "No page mentioned it.",
                "evidence": evidence,
            }
        ],
    }


def test_markdown_says_no_source_like_html():
    report = _report([])
    assert "No verified source quote." in render_html(report)
    md = render_markdown(report)
    assert "No verified source quote." in md
    assert "Sources:" not in md


def test_markdown_note_only_when_no_sources_kept():
    quote = "The bridge was opened to traffic in 1932 after six years of work."
    md = render_markdown(_report([{"url": "https://example.org/b", "title": "Bridge", "quote": quote}]))
    assert "Sources:" in md
    assert "No verified source quote." not in md


def test_dry_run_missing_file_fails_like_real_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    missing = str(tmp_path / "missing.mp4")
    with pytest.raises(SystemExit) as exc:
        main([missing, "--dry-run", "--cache", str(tmp_path / "cache")])
    assert str(exc.value) == f"file not found: {missing}"
    assert "Estimated" not in capsys.readouterr().out


def test_dry_run_with_cached_transcript_needs_no_file(tmp_path, monkeypatch):
    # A real run would not read the file either, so the estimates still print.
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    missing = str(tmp_path / "gone.mp4")
    cache = pipeline.DiskCache(tmp_path / "cache")
    cache.set("transcript", pipeline.transcript_cache_key(missing), {"text": "hi", "words": []})
    result = pipeline.run(
        missing,
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=2,
        dry_run=True,
    )
    assert result["dry_run"] is True


def test_dry_run_url_needs_no_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    result = pipeline.run(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=2,
        dry_run=True,
    )
    assert result["dry_run"] is True

import io
import sys

from vfc import cli, pipeline


def _narrow_stdout(monkeypatch):
    # stdout piped to a file on Windows uses the ANSI code page, and a
    # Linux service may run with an ASCII locale.
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252"))
    return raw


def test_report_path_outside_stdout_encoding_does_not_crash(monkeypatch, tmp_path):
    raw = _narrow_stdout(monkeypatch)
    monkeypatch.setattr(cli, "run", lambda *a, **k: {"input": "clip.mp4", "claims": []})
    out = tmp_path / "報告"
    cli.main(["clip.mp4", "-o", str(out), "--cache", str(tmp_path / "c")])
    sys.stdout.flush()
    printed = raw.getvalue().decode("cp1252")
    assert "No checkable claims found." in printed
    assert "\\u5831\\u544a" in printed


def test_dry_run_model_outside_stdout_encoding_does_not_crash(monkeypatch, tmp_path):
    raw = _narrow_stdout(monkeypatch)
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "TAVILY_API_KEY", "BRAVE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"")
    monkeypatch.setattr(pipeline, "media_duration", lambda path: None)
    cli.main([str(video), "--dry-run", "--model", "モデル", "--cache", str(tmp_path / "c")])
    sys.stdout.flush()
    printed = raw.getvalue().decode("cp1252")
    assert "claim model: \\u30e2" in printed

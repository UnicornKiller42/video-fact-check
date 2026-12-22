"""An output folder that cannot be used is reported before any paid call."""

import os

import pytest

import vfc.cli as cli
import vfc.pipeline as pipeline


@pytest.fixture
def calls(monkeypatch):
    made = []
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "resolve_search", lambda c: "fake")
    monkeypatch.setattr(pipeline, "prepare_audio", lambda s, w: made.append("audio"))
    monkeypatch.setattr(pipeline, "complete", lambda *a: made.append("model"))
    return made


def _main(tmp_path, out):
    source = tmp_path / "talk ü.mp4"
    source.write_text("video")
    with pytest.raises(SystemExit) as exc:
        cli.main([str(source), "-o", str(out), "--cache", str(tmp_path / "cache")])
    return exc.value.code


def test_output_path_that_is_a_file(tmp_path, calls):
    out = tmp_path / "report.md"
    out.write_text("old")
    assert _main(tmp_path, out) == f"Cannot write reports to {out}: it is a file, not a folder"
    assert calls == []
    assert out.read_text() == "old"


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_output_folder_that_cannot_be_written(tmp_path, calls):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o555)
    try:
        assert _main(tmp_path, locked / "out") == (
            f"Cannot write reports to {locked / 'out'}: Permission denied"
        )
        assert _main(tmp_path, locked) == f"Cannot write reports to {locked}: Permission denied"
    finally:
        locked.chmod(0o755)
    assert calls == []


def test_write_failure_is_one_line(tmp_path, monkeypatch):
    def fail(report, out_dir):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(pipeline, "_write_report", fail)
    with pytest.raises(SystemExit) as exc:
        pipeline.write_report({}, tmp_path / "out")
    assert exc.value.code == f"Cannot write reports to {tmp_path / 'out'}: No space left on device"


def _old_reports(out):
    out.mkdir()
    for name in ("report.html", "report.md", "report.json"):
        (out / name).write_text(f"old {name}")


def _assert_old_reports_only(out):
    assert sorted(p.name for p in out.iterdir()) == ["report.html", "report.json", "report.md"]
    for name in ("report.html", "report.md", "report.json"):
        assert (out / name).read_text() == f"old {name}"


def _fail_on(monkeypatch, marker, exc):
    real = pipeline.Path.write_text

    def write_text(self, *args, **kwargs):
        if marker in self.name:
            raise exc
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pipeline.Path, "write_text", write_text)


def test_write_failure_keeps_previous_reports(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _old_reports(out)
    _fail_on(monkeypatch, "report.md", OSError(28, "No space left on device"))
    with pytest.raises(SystemExit) as exc:
        pipeline.write_report({}, out)
    assert exc.value.code == f"Cannot write reports to {out}: No space left on device"
    _assert_old_reports_only(out)


def test_ctrl_c_keeps_previous_reports(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _old_reports(out)
    _fail_on(monkeypatch, "report.json", KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        pipeline.write_report({}, out)
    _assert_old_reports_only(out)


def test_reports_replace_older_ones_together(tmp_path):
    out = tmp_path / "out"
    _old_reports(out)
    pipeline.write_report({}, out)
    assert sorted(p.name for p in out.iterdir()) == ["report.html", "report.json", "report.md"]
    for name in ("report.html", "report.md", "report.json"):
        assert not (out / name).read_text().startswith("old ")


def test_failed_run_leaves_no_output_folder(tmp_path, calls, monkeypatch):
    # The check must not create the folder: a run that stops on a
    # mistyped input file would otherwise leave an empty one behind.
    def missing(source, work):
        raise SystemExit(f"file not found: {source}")

    monkeypatch.setattr(pipeline, "prepare_audio", missing)
    out = tmp_path / "new" / "out"
    assert _main(tmp_path, out).startswith("file not found: ")
    assert not (tmp_path / "new").exists()


def test_output_folder_under_a_file(tmp_path, calls):
    parent = tmp_path / "notes.txt"
    parent.write_text("old")
    out = parent / "out"
    assert _main(tmp_path, out) == f"Cannot write reports to {out}: Not a directory"
    assert calls == []


def test_folder_named_like_a_report_keeps_previous_reports(tmp_path):
    # report.html was replaced before os.replace onto the report.md folder
    # failed, which left a new report.html next to the old report.json.
    out = tmp_path / "out"
    out.mkdir()
    (out / "report.html").write_text("old report.html")
    (out / "report.md").mkdir()
    (out / "report.json").write_text("old report.json")
    with pytest.raises(SystemExit) as exc:
        pipeline.write_report({}, out)
    assert str(exc.value.code).startswith(f"Cannot write reports to {out}: ")
    assert "report.md" in str(exc.value.code)
    assert sorted(p.name for p in out.iterdir()) == ["report.html", "report.json", "report.md"]
    assert (out / "report.html").read_text() == "old report.html"
    assert (out / "report.json").read_text() == "old report.json"

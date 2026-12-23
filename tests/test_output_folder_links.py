"""A broken -o link, or a folder in a report's place, stops a run up front.

Both passed the output folder check and failed only when the reports were
written, after transcription, the model and search had been paid for.
"""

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
    monkeypatch.setattr(pipeline, "transcribe", lambda *a, **k: made.append("transcribe"))
    monkeypatch.setattr(pipeline, "complete", lambda *a: made.append("model"))
    monkeypatch.setattr(pipeline, "search", lambda *a, **k: made.append("search"))
    monkeypatch.setattr(pipeline, "fetch_page", lambda *a, **k: made.append("page"))
    return made


def _main(tmp_path, out):
    source = tmp_path / "talk.mp4"
    source.write_text("video")
    with pytest.raises(SystemExit) as exc:
        cli.main([str(source), "-o", str(out), "--cache", str(tmp_path / "cache")])
    return exc.value.code


def test_broken_link_as_output_folder(tmp_path, calls):
    out = tmp_path / "out"
    out.symlink_to(tmp_path / "gone", target_is_directory=True)
    assert _main(tmp_path, out) == f"Cannot write reports to {out}: it is a broken link"
    assert calls == []
    assert out.is_symlink() and not (tmp_path / "gone").exists()


def test_broken_link_above_output_folder(tmp_path, calls):
    link = tmp_path / "runs"
    link.symlink_to(tmp_path / "gone", target_is_directory=True)
    out = link / "today"
    assert _main(tmp_path, out) == f"Cannot write reports to {out}: {link} is a broken link"
    assert calls == []
    assert not (tmp_path / "gone").exists()


@pytest.mark.parametrize("name", ["report.json", "report.html", "report.md"])
def test_folder_in_a_reports_place(tmp_path, calls, name):
    out = tmp_path / "out"
    out.mkdir()
    (out / name).mkdir()
    assert _main(tmp_path, out) == (
        f"Cannot write reports to {out}: {name} is a folder, not a file"
    )
    assert calls == []
    assert (out / name).is_dir()


def test_link_to_folder_in_a_reports_place_is_not_refused(tmp_path, calls):
    # As in write_report, the link itself is replaced by the report.
    out = tmp_path / "out"
    out.mkdir()
    target = tmp_path / "elsewhere"
    target.mkdir()
    (out / "report.md").symlink_to(target, target_is_directory=True)
    pipeline._check_out_dir(out)


def test_working_link_to_output_folder_is_not_refused(tmp_path):
    target = tmp_path / "real"
    target.mkdir()
    out = tmp_path / "out"
    out.symlink_to(target, target_is_directory=True)
    pipeline._check_out_dir(out)
    pipeline._check_out_dir(out / "new")


def test_exit_status_is_one(tmp_path, calls):
    out = tmp_path / "out"
    out.symlink_to(tmp_path / "gone", target_is_directory=True)
    source = tmp_path / "talk.mp4"
    source.write_text("video")
    with pytest.raises(SystemExit) as exc:
        cli.main([str(source), "-o", str(out), "--cache", str(tmp_path / "cache")])
    # A message, not a number: Python prints it and exits with status 1.
    assert isinstance(exc.value.code, str)
    assert os.path.lexists(out)

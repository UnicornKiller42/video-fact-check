"""A report name that is a symlink to a folder is replaced, not refused.

Patch 3 refused a folder in a report's place, but Path.is_dir() follows
links, so a report.md that linked to a folder was refused too. os.replace
renames over the link itself, as it does for a link to a file, so the
report is written where it was asked for and the linked folder is left
alone.
"""

import pytest

import vfc.pipeline as pipeline


def test_symlink_to_folder_is_replaced_by_the_report(tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "keep.txt").write_text("untouched")
    out = tmp_path / "out"
    out.mkdir()
    (out / "report.md").symlink_to(target, target_is_directory=True)
    pipeline.write_report({}, out)
    md = out / "report.md"
    assert not md.is_symlink()
    assert md.is_file()
    assert sorted(p.name for p in target.iterdir()) == ["keep.txt"]
    assert (target / "keep.txt").read_text() == "untouched"
    assert sorted(p.name for p in out.iterdir()) == ["report.html", "report.json", "report.md"]


def test_real_folder_is_still_refused(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "report.md").mkdir()
    with pytest.raises(SystemExit):
        pipeline.write_report({}, out)
    assert (out / "report.md").is_dir()

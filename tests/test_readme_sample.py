"""README.md links examples/sample/ and says make_sample.py builds it again."""

import runpy
import shutil
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.mark.parametrize("name", ["report.html", "report.md", "report.json"])
def test_sample_reports_match_what_make_sample_builds(tmp_path, name):
    copy = tmp_path / "examples"
    shutil.copytree(EXAMPLES, copy)
    runpy.run_path(str(copy / "make_sample.py"))
    built = (copy / "sample" / name).read_text(encoding="utf-8")
    kept = (EXAMPLES / "sample" / name).read_text(encoding="utf-8")
    assert kept == built

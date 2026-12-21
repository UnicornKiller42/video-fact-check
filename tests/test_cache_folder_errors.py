"""A cache folder that cannot be used ends the run with one line, not a traceback."""

import os

import pytest

import vfc.cli as cli


def _main(tmp_path, cache, *extra):
    source = tmp_path / "talk.wav"
    source.write_bytes(b"")
    with pytest.raises(SystemExit) as exc:
        cli.main([str(source), "-o", str(tmp_path / "out"), "--cache", str(cache), *extra])
    return exc.value.code


@pytest.mark.parametrize("extra", [(), ("--dry-run",)])
def test_cache_path_that_is_a_file(tmp_path, extra):
    cache = tmp_path / "notes.txt"
    cache.write_text("keep me")
    assert _main(tmp_path, cache, *extra) == (
        f"Cannot use cache folder {cache}: it is a file, not a folder"
    )
    assert cache.read_text() == "keep me"


def test_cache_inside_a_file(tmp_path):
    parent = tmp_path / "notes.txt"
    parent.write_text("keep me")
    code = _main(tmp_path, parent / "cache", "--dry-run")
    assert isinstance(code, str)
    assert code.startswith(f"Cannot use cache folder {parent / 'cache'}: ")


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_cache_folder_that_cannot_be_created(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o555)
    try:
        assert _main(tmp_path, locked / "cache", "--dry-run") == (
            f"Cannot use cache folder {locked / 'cache'}: Permission denied"
        )
    finally:
        locked.chmod(0o755)

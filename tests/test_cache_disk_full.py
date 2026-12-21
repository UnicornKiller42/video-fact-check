import errno
import json
from pathlib import Path

import vfc.cache as cache_mod
import vfc.cli as cli
import vfc.pipeline as pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"

CLAIMS = json.dumps(
    {
        "claims": [
            {
                "text": "NASA landed twelve astronauts on the Moon.",
                "transcript_span": "NASA landed twelve astronauts on the Moon",
                "start": 0.0,
                "end": 2.0,
                "kind": "fact",
            }
        ]
    }
)


def _disk_full(*args, **kwargs):
    raise OSError(errno.ENOSPC, "No space left on device")


def test_full_disk_on_cache_write_still_writes_reports(monkeypatch, tmp_path, capsys):
    transcript = json.loads(FIXTURE.read_text())
    calls = []
    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: calls.append("whisper") or transcript)
    monkeypatch.setattr(pipeline, "complete", lambda *args: CLAIMS)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])
    # The cache folder can be made, but no file can be written in it.
    monkeypatch.setattr(cache_mod.tempfile, "mkstemp", _disk_full)
    source = tmp_path / "talk.mp3"
    source.write_text("audio")
    out = tmp_path / "out"

    cli.main([str(source), "-o", str(out), "--cache", str(tmp_path / "cache")])

    assert calls == ["whisper"]
    assert (out / "report.html").exists()
    err = capsys.readouterr().err
    assert "Traceback" not in err
    # Said once, not for every cache write.
    assert err.count("No space left on device") == 1
    assert "cache" in err.lower()


def test_failed_cache_write_leaves_no_temporary_file(monkeypatch, tmp_path, capsys):
    cache = cache_mod.DiskCache(tmp_path / "cache")
    monkeypatch.setattr(cache_mod.json, "dump", _disk_full)
    cache.set("llm", "key", "reply")
    assert cache.get("llm", "key") is None
    assert list((tmp_path / "cache" / "llm").iterdir()) == []
    assert "No space left on device" in capsys.readouterr().err


def test_namespace_folder_that_cannot_be_made_is_a_miss(monkeypatch, tmp_path, capsys):
    cache = cache_mod.DiskCache(tmp_path / "cache")
    monkeypatch.setattr(cache_mod.Path, "mkdir", _disk_full)
    assert cache.get("page", "https://example.org/") is None
    cache.set("page", "https://example.org/", "text")
    assert "No space left on device" in capsys.readouterr().err

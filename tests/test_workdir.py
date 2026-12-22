import json
from pathlib import Path

import vfc.pipeline as pipeline
import vfc.transcribe as transcribe_mod
from vfc.cache import DiskCache

FIXTURE = Path(__file__).parent / "fixtures" / "transcript.json"


def test_each_url_is_transcribed_from_its_own_download(monkeypatch, tmp_path):
    downloads = {"https://youtu.be/AAA": "wav", "https://youtu.be/BBB": "webm"}
    yt_cmds = []

    def fake_run(cmd, check, capture_output, stdin=None):
        out_dir = None
        if cmd[0] == "yt-dlp":
            yt_cmds.append(cmd)
            url = cmd[-1]
            template = Path(cmd[cmd.index("-o") + 1])
            out_dir = template.parent
            # A WAV for the first URL, a webm for the second: in a shared
            # folder the old audio.wav sorts first and wins.
            (out_dir / f"audio.{downloads[url]}").write_text(url)
        elif cmd[0] == "ffmpeg":
            src = Path(cmd[cmd.index("-i") + 1])
            Path(cmd[-1]).write_text(src.read_text())

    seen = []

    def fake_transcribe(audio, cache=None):
        text = Path(audio).read_text()
        seen.append(text)
        return {"text": text, "words": []}

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(
        pipeline, "complete", lambda *args: json.dumps({"claims": []})
    )
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])

    cache_dir = tmp_path / "cache"
    for url in downloads:
        pipeline.run(
            url,
            out_dir=tmp_path / "out",
            cache_dir=cache_dir,
            model=None,
            provider=None,
            max_claims=1,
            dry_run=False,
        )

    assert seen == list(downloads)
    cache = DiskCache(cache_dir)
    for url in downloads:
        assert cache.get("transcript", url)["text"] == url
    assert not (cache_dir / "work").exists()
    assert all("--force-overwrites" in cmd for cmd in yt_cmds)


def test_video_link_inside_a_playlist_transcribes_only_that_video(monkeypatch, tmp_path):
    # yt-dlp downloads the whole playlist for a watch?v=...&list=... link
    # unless told not to. Every entry is written to the same audio.wav, so
    # with --force-overwrites the last video in the list would be transcribed
    # and cached under the first one's URL.
    url = "https://www.youtube.com/watch?v=AAA&list=PL123"

    def fake_run(cmd, check, capture_output, stdin=None):
        assert cmd[0] == "yt-dlp"
        out = Path(cmd[cmd.index("-o") + 1]).parent / "audio.wav"
        entries = ["AAA"] if "--no-playlist" in cmd else ["AAA", "BBB", "CCC"]
        if "--playlist-items" in cmd:
            entries = entries[: int(cmd[cmd.index("--playlist-items") + 1])]
        for video in entries:
            out.write_text(video)

    seen = []

    def fake_transcribe(audio, cache=None):
        seen.append(Path(audio).read_text())
        return {"text": "", "words": []}

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(pipeline, "complete", lambda *args: json.dumps({"claims": []}))
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: [])

    pipeline.run(
        url,
        out_dir=tmp_path / "out",
        cache_dir=tmp_path / "cache",
        model=None,
        provider=None,
        max_claims=1,
        dry_run=False,
    )
    assert seen == ["AAA"]


def test_playlist_link_downloads_one_video_not_the_whole_list(monkeypatch, tmp_path):
    cmds = []

    def fake_run(cmd, check, capture_output, stdin=None):
        cmds.append(cmd)
        (Path(cmd[cmd.index("-o") + 1]).parent / "audio.wav").write_text("x")

    monkeypatch.setattr(transcribe_mod.subprocess, "run", fake_run)
    transcribe_mod.download_audio("https://www.youtube.com/playlist?list=PL123", tmp_path)
    (cmd,) = cmds
    assert cmd[cmd.index("--playlist-items") + 1] == "1"

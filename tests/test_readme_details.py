"""README.md details that are easy to let drift from the code."""

import json

from vfc.claims import parse_claims
from vfc.report import render_html, render_json, render_markdown, summary_line

TRANSCRIPT = {"text": "In 1969 NASA landed twelve astronauts on the Moon.", "words": []}
LEFT_OUT = {"text": "People landed on Mars in 1971.", "transcript_span": "landed on Mars"}


def _report_with_left_out_claim():
    skipped: list[dict] = []
    parse_claims(json.dumps({"claims": [LEFT_OUT]}), TRANSCRIPT, skipped=skipped)
    return {"input": "a.mp3", "claims": [], "skipped_claims": skipped}


def test_summary_says_how_many_and_why_but_reports_also_say_which():
    report = _report_with_left_out_claim()
    line = summary_line(report)
    assert "1 claim was left out: the quoted words are not in the transcript." in line
    assert LEFT_OUT["text"] not in line
    assert LEFT_OUT["text"] in render_markdown(report)
    assert LEFT_OUT["text"] in render_html(report)


def _rate_limit(retry_after):
    import io
    import urllib.error
    from email.message import Message

    headers = Message()
    headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(
        "https://api.example/", 429, "Too Many Requests", headers, io.BytesIO(b"{}")
    )


def test_retry_after_up_to_a_minute_is_waited_and_a_longer_one_ends_the_run():
    from vfc.errors import retry_wait

    assert retry_wait(_rate_limit("60"), 0) == 60.0
    # Not cut down to a minute: no wait at all, the error ends the run.
    assert retry_wait(_rate_limit("61"), 0) is None


def test_wav_in_a_folder_with_a_colon_is_copied_through_ffmpeg(monkeypatch, tmp_path):
    import vfc.transcribe as transcribe_mod

    copied = []
    monkeypatch.setattr(
        transcribe_mod, "extract_audio", lambda source, dest: copied.append(source)
    )
    folder = tmp_path / "talks: 2026"
    folder.mkdir()
    wav = folder / "clip.wav"
    wav.write_bytes(b"RIFF")
    plain = tmp_path / "clip.wav"
    plain.write_bytes(b"RIFF")
    work = tmp_path / "work"

    assert transcribe_mod.prepare_audio(str(wav), work) == work / "audio.wav"
    assert copied == [wav]
    assert transcribe_mod.prepare_audio(str(plain), work) == plain
    assert copied == [wav]


def test_confidence_is_a_fraction_in_markdown_and_json_and_a_percentage_in_html():
    claim = {
        "text": "The Moon is 384,400 km away.",
        "transcript_span": "384,400 km",
        "start": 1.0,
        "end": 2.0,
        "verdict": "supported",
        "confidence": 0.85,
        "evidence": [],
    }
    report = {"input": "a.mp3", "claims": [claim]}
    assert "(confidence 0.85)" in render_markdown(report)
    assert ">85%<" in render_html(report)
    assert render_json(report)["claims"][0]["confidence"] == 0.85


def test_exit_status_is_1_for_an_error_and_2_for_a_bad_option(tmp_path):
    import pytest

    from vfc import cli

    def status(argv):
        with pytest.raises(SystemExit) as exc:
            cli.main(argv)
        code = exc.value.code
        # A message given to SystemExit is printed on stderr with status 1.
        return 1 if isinstance(code, str) else code

    cache = ["--cache", str(tmp_path / "c")]
    assert status([str(tmp_path / "missing.mp4"), "--dry-run", *cache]) == 1
    assert status(["clip.mp4", "--max-claims", "0", "--dry-run", *cache]) == 1
    assert status(["clip.mp4", "--no-such-option"]) == 2
    assert status(["clip.mp4", "--max-claims"]) == 2


def test_readme_names_every_status_2_case(tmp_path, capsys):
    """argparse refuses these before vfc runs, with the usage and status 2, not 1."""
    from pathlib import Path

    import pytest

    from vfc import cli

    cache = ["--cache", str(tmp_path / "c")]
    for argv in (
        [],
        ["clip.mp4", "--search", "bing", "--dry-run", *cache],
        ["clip.mp4", "--provider", "mistral", "--dry-run", *cache],
        ["clip.mp4", "--max-claims", "two", "--dry-run", *cache],
        ["clip.mp4", "--max-claims", "2.5", "--dry-run", *cache],
    ):
        with pytest.raises(SystemExit) as exc:
            cli.main(argv)
        assert exc.value.code == 2, argv
        assert "usage: vfc" in capsys.readouterr().err

    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert (
        "an unknown option, an option without its value, a missing input, "
        "a `--search` or `--provider` name not in its list, or a `--max-claims` value "
        "that is not a whole number prints the usage and ends with status 2"
    ) in " ".join(readme.split())


def test_search_default_is_tavily_then_brave_then_duckduckgo_only_when_allowed(monkeypatch):
    import pytest

    from vfc.cli import build_parser
    from vfc.search import resolve_search

    for name in ("TAVILY_API_KEY", "BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY", "VFC_ALLOW_DDG"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit):
        resolve_search(None)
    monkeypatch.setenv("VFC_ALLOW_DDG", "1")
    assert resolve_search(None) == "duckduckgo"
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "k")
    assert resolve_search(None) == "brave"
    monkeypatch.setenv("TAVILY_API_KEY", "k")
    assert resolve_search(None) == "tavily"

    help_text = " ".join(build_parser().format_help().split())
    for name in ("TAVILY_API_KEY", "BRAVE_API_KEY or BRAVE_SEARCH_API_KEY", "VFC_ALLOW_DDG=1"):
        assert name in help_text


def test_provider_default_is_openai_then_anthropic_and_needs_a_key(monkeypatch):
    import pytest

    from vfc.cli import build_parser
    from vfc.llm import resolve_provider

    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit):
        resolve_provider(None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    assert resolve_provider(None) == "anthropic"
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    assert resolve_provider(None) == "openai"

    from pathlib import Path

    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    row = next(line for line in readme.splitlines() if line.startswith("| `--provider"))
    assert "`ANTHROPIC_API_KEY`" in row and "stops" in row
    help_text = " ".join(build_parser().format_help().split())
    assert "anthropic if ANTHROPIC_API_KEY is set" in help_text


def test_readme_lists_version_option(capsys):
    from pathlib import Path

    import pytest

    from vfc import __version__
    from vfc.cli import build_parser

    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert any(line.startswith("| `--version` |") for line in readme.splitlines())
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"vfc {__version__}"


def test_cache_never_expires_and_keeps_a_transcript_whatever_made_it(monkeypatch, tmp_path):
    from pathlib import Path

    from vfc import pipeline
    from vfc.cli import build_parser

    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "Nothing in the cache expires" in readme
    assert "delete the cache folder or pass another `--cache`" in readme
    assert build_parser().parse_args(["clip.mp4"]).cache == ".vfc-cache"

    calls = {"transcribe": 0, "search": 0, "fetch": 0}

    def fake_transcribe(audio, cache=None):
        calls["transcribe"] += 1
        return {"text": TRANSCRIPT["text"], "words": []}

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            claim = {"text": "NASA landed twelve astronauts.", "transcript_span": "NASA landed"}
            return json.dumps({"claims": [{**claim, "start": 0.0, "end": 1.0}]})
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    def fake_search(query, limit, backend):
        calls["search"] += 1
        return [{"url": "https://example.test/a", "title": "A"}]

    def fake_fetch(url):
        calls["fetch"] += 1
        return "page text"

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "resolve_search", lambda choice: "fake")
    monkeypatch.setattr(pipeline, "search", fake_search)
    monkeypatch.setattr(pipeline, "fetch_page", fake_fetch)
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF")

    def run():
        return pipeline.run(
            str(clip),
            out_dir=tmp_path / "out",
            cache_dir=tmp_path / "cache",
            model=None,
            provider=None,
            max_claims=1,
            dry_run=False,
        )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    run()
    # Setting a Whisper key does not make the cached local transcript stale.
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    run()
    assert calls == {"transcribe": 1, "search": 1, "fetch": 1}


def test_max_claims_keeps_the_model_s_first_claims_and_lists_no_others():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "keeps the first `--max-claims` claims in the order the model listed them" in readme
    assert "neither checked nor listed in `skipped_claims`" in readme
    skill = (root / "skills" / "fact-check-video" / "SKILL.md").read_text(encoding="utf-8")
    assert "`skipped_claims`" in skill and "`no_speech`" in skill

    said = ["A costs 5 dollars.", "B weighs 7 kilos.", "C is the best.", "D is 9 metres."]
    transcript = {"text": " ".join(said), "words": []}

    def item(text, start, **extra):
        return {"text": text, "transcript_span": text, "start": start, "end": start + 1, **extra}

    opinion = item(said[2], 6, kind="opinion")
    items = [item(said[3], 9), opinion, item(said[0], 0), item(said[1], 2)]
    skipped: list[dict] = []
    kept = parse_claims(json.dumps({"claims": items}), transcript, max_claims=2, skipped=skipped)
    # The model's first two facts, not the first two in the video; the
    # opinion and the claim past the limit are not listed as left out.
    assert [claim.text for claim in kept] == ["D is 9 metres.", "A costs 5 dollars."]
    assert skipped == []


def test_quickstart_install_matches_pyproject():
    tomllib = __import__("pytest").importorskip("tomllib")
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    readme = (root / "README.md").read_text(encoding="utf-8")
    quickstart = readme.split("## Quickstart", 1)[1].split("\n## ", 1)[0]

    assert project["scripts"]["vfc"] == "vfc.cli:main"
    assert project["requires-python"] == ">=3.10"
    assert "Python 3.10+" in quickstart
    assert f"pip install {project['name']}" not in readme  # not on PyPI
    assert "pip install .\n" in quickstart

    # yt-dlp comes with `pip install .`; ffmpeg does not.
    (yt_dlp,) = [d for d in project["dependencies"] if d.startswith("yt-dlp")]
    assert yt_dlp == "yt-dlp>=2026.7.4"
    assert "`pip install .` installs yt-dlp 2026.07.04 or newer" in quickstart
    assert not any("ffmpeg" in d for d in project["dependencies"])
    assert "pip does not install ffmpeg" in quickstart

    (whisper,) = project["optional-dependencies"]["local"]
    assert whisper.startswith("faster-whisper")
    assert "pip install '.[local]'" in quickstart


def test_readme_status_0_list_counts_help_version_and_closed_pipe(capsys):
    from pathlib import Path

    import pytest

    from vfc.cli import main

    for option in ("--help", "--version"):
        with pytest.raises(SystemExit) as stop:
            main([option])
        assert stop.value.code == 0
    capsys.readouterr()

    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "Only a finished run or dry run ends with status 0" not in readme
    assert (
        "Status 0 means a finished run or dry run, `--help` or `--version`, "
        "or output piped into a command that stopped reading early"
    ) in readme


def test_readme_youtube_link_forms_match_the_ones_that_get_links():
    from pathlib import Path

    from vfc.timestamps import youtube_video_id

    readme = " ".join(
        (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8").split()
    )
    assert (
        "Watch, shorts, live and embed links from youtube.com, m.youtube.com and "
        "music.youtube.com work, and so do youtu.be links and embed links from "
        "youtube-nocookie.com"
    ) in readme
    assert "a local video or audio file" in readme

    video = "dQw4w9WgXcQ"
    for host in ("www.youtube.com", "m.youtube.com", "music.youtube.com"):
        for path in (f"/watch?v={video}", f"/shorts/{video}", f"/live/{video}", f"/embed/{video}"):
            assert youtube_video_id(f"https://{host}{path}") == video, (host, path)
    assert youtube_video_id(f"https://youtu.be/{video}") == video
    assert youtube_video_id(f"https://www.youtube-nocookie.com/embed/{video}") == video
    # Named in the README as giving plain timestamps.
    assert youtube_video_id(f"https://www.youtube-nocookie.com/watch?v={video}") is None
    assert youtube_video_id(f"https://www.youtube-nocookie.com/shorts/{video}") is None
    assert youtube_video_id(f"https://vimeo.com/{video}") is None


def _readme_text() -> str:
    from pathlib import Path

    return " ".join((Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8").split())


def test_readme_counts_an_empty_input_as_a_status_1_error(tmp_path):
    import pytest

    from vfc import cli

    for empty in ("", "  "):
        with pytest.raises(SystemExit) as exc:
            cli.main([empty, "--dry-run", "--cache", str(tmp_path / "c")])
        assert isinstance(exc.value.code, str) and "No input given" in exc.value.code
    assert not (tmp_path / "c").exists()
    assert "such as a missing key, an empty input, an input file that is not found" in _readme_text()


def test_readme_search_query_drops_operators_and_skips_an_empty_one(monkeypatch):
    from vfc import search

    assert search.search_query('Yakutsk reaches -40 "degrees"') == "Yakutsk reaches 40 degrees"
    assert search.search_query("a well-known 3-2 win") == "a well-known 3-2 win"

    def no_call(*_args):
        raise AssertionError("an empty query was sent")

    monkeypatch.setattr(search, "_duckduckgo", no_call)
    assert search.search('" - --', backend="duckduckgo") == []

    readme = _readme_text()
    assert "Each claim is searched as written, cut to" not in readme
    assert "double quotes and a `-` at the start of a word are dropped" in readme
    assert "a claim with nothing left to search for is not searched and gets no results" in readme


def test_readme_link_trailers_match_the_ones_left_out():
    from vfc.report import _md_escape

    for end in (".", ",", ":", ";", "!", "?", "'", '"', "`", "*", "_", "~~", "”", "。"):
        assert "<https://example.org/a>" in _md_escape(f"see https://example.org/a{end} now"), end
    assert "<https://example.org/~user/a_b>" in _md_escape("https://example.org/~user/a_b")
    assert "<https://en.wikipedia.org/wiki/Heat_(film)>" in _md_escape(
        "https://en.wikipedia.org/wiki/Heat_(film))"
    )
    assert (
        "Punctuation right after a link is left out of it: a full stop, comma, colon, "
        "semicolon, `!`, `?`, quote mark or backtick, the closing `*`, `_` or `~` of emphasis"
    ) in _readme_text()


def test_reports_do_not_say_cached_pages_were_retrieved_at_run_time(monkeypatch, tmp_path):
    # Nothing in the cache expires, so a rerun builds its verdicts from pages
    # fetched in an earlier run; the reports and README must not say "at run time".
    from pathlib import Path

    from vfc import pipeline
    from vfc.report import DISCLAIMER, FOOTER_LINES

    fetches = []

    def fake_complete(provider, model, system, user):
        if system == pipeline.CLAIM_SYSTEM:
            claim = {"text": "NASA landed twelve astronauts.", "transcript_span": "NASA landed"}
            return json.dumps({"claims": [{**claim, "start": 0.0, "end": 1.0}]})
        return json.dumps({"verdict": "unverifiable", "confidence": 0, "evidence": []})

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: dict(TRANSCRIPT))
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "resolve_search", lambda choice: "fake")
    monkeypatch.setattr(
        pipeline, "search", lambda q, limit, backend: [{"url": "https://example.test/a", "title": "A"}]
    )
    monkeypatch.setattr(pipeline, "fetch_page", lambda url: fetches.append(url) or "page text")
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF")
    for out in ("first", "second"):
        pipeline.run(
            str(clip),
            out_dir=tmp_path / out,
            cache_dir=tmp_path / "cache",
            model=None,
            provider=None,
            max_claims=1,
            dry_run=False,
        )
    # The second report rests on the page the first run fetched.
    assert fetches == ["https://example.test/a"]
    md = (tmp_path / "second" / "report.md").read_text(encoding="utf-8")
    page = (tmp_path / "second" / "report.html").read_text(encoding="utf-8")
    for text in (DISCLAIMER, " ".join(FOOTER_LINES)):
        assert "at run time" not in text
        assert "an earlier one" in text
        assert text in md
    assert "an earlier one" in page
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    disclaimer = readme.split("## Disclaimer", 1)[1].split("##", 1)[0]
    assert "in an earlier run" in disclaimer


def test_readme_says_local_whisper_loads_its_model_from_hugging_face(monkeypatch, tmp_path):
    import sys
    import types
    from pathlib import Path

    from vfc.transcribe import _faster_whisper

    loaded = []

    class WhisperModel:
        def __init__(self, name, **kwargs):
            loaded.append(name)

        def transcribe(self, audio, word_timestamps=False):
            return iter([]), None

    module = types.ModuleType("faster_whisper")
    module.WhisperModel = WhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    _faster_whisper(tmp_path / "clip.wav")
    # A model size, not a folder: faster-whisper fetches it from Hugging Face.
    assert loaded == ["base"]
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    keys = readme.split("## Keys", 1)[1].split("\n## ", 1)[0]
    assert "The audio is then not uploaded" in keys
    assert "`base` model from Hugging Face" in keys
    assert "`HF_HUB_OFFLINE=1`" in keys


def test_readme_names_every_way_a_claim_becomes_unverifiable(monkeypatch, tmp_path):
    # An unverifiable label is not always the model's reading of pages: with
    # no readable page the model is not asked, and an unreadable verdict is
    # replaced. The README and the skill must not say it means "false".
    from pathlib import Path

    from vfc import pipeline
    from vfc.report import FOOTER_LINES

    calls = []
    results = {"hits": []}

    def fake_complete(provider, model, system, user):
        calls.append(system)
        claim = {"text": "NASA landed twelve astronauts.", "transcript_span": "NASA landed"}
        return json.dumps({"claims": [{**claim, "start": 0.0, "end": 1.0}]})

    def fail_fetch(url):
        raise OSError("blocked")

    monkeypatch.setattr(pipeline, "prepare_audio", lambda source, work: Path(source))
    monkeypatch.setattr(pipeline, "transcribe", lambda audio, cache=None: dict(TRANSCRIPT))
    monkeypatch.setattr(pipeline, "complete", fake_complete)
    monkeypatch.setattr(pipeline, "resolve_provider", lambda p: "fake")
    monkeypatch.setattr(pipeline, "default_model", lambda p: "fake-model")
    monkeypatch.setattr(pipeline, "resolve_search", lambda choice: "fake")
    monkeypatch.setattr(pipeline, "search", lambda q, limit, backend: results["hits"])
    monkeypatch.setattr(pipeline, "fetch_page", fail_fetch)
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF")
    reasons = []
    for hits in ([], [{"url": "https://example.test/a", "title": "A"}]):
        results["hits"] = hits
        report = pipeline.run(
            str(clip),
            out_dir=tmp_path / "out",
            cache_dir=tmp_path / "cache",
            model=None,
            provider=None,
            max_claims=1,
            dry_run=False,
        )
        (claim,) = report["claims"]
        assert (claim["verdict"], claim["confidence"]) == ("unverifiable", 0.0)
        reasons.append(claim["reasoning"])
    assert reasons == [pipeline.NO_RESULTS_REASONING, pipeline.NO_SOURCES_REASONING]
    # Only the claim list was asked for: no verdict call without a page.
    assert calls == [pipeline.CLAIM_SYSTEM]

    passages = [{"url": "https://example.test/a", "title": "A", "text": "page text"}]
    for reply in ("not json", json.dumps({"verdict": "false", "confidence": 0.9})):
        monkeypatch.setattr(pipeline, "complete", lambda *args, reply=reply: reply)
        verdict = pipeline.judge_claim("fake", "fake-model", "A claim.", passages)
        assert (verdict["verdict"], verdict["confidence"]) == ("unverifiable", 0.0)

    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    bullet = readme.split("- **unverifiable** — ", 1)[1].split("\n", 1)[0]
    assert "with confidence 0, when the search found no pages" in bullet
    assert "could be fetched or had text, in which case the model is not asked" in bullet
    assert "the model's verdict could not be read or was not one of these four labels" in bullet
    assert "never means the claim is false" in bullet
    assert "not that it is false" in FOOTER_LINES[-1]
    skill = (root / "skills" / "fact-check-video" / "SKILL.md").read_text(encoding="utf-8")
    assert "unverifiable means the tool did not confirm or refute the claim, not that it is false" in skill
    assert "the pages did not confirm the claim" not in skill


def test_skill_names_every_reason_a_claim_is_skipped():
    # The skill once said skipped claims were only those whose quote or time
    # was not found; a claim with no quote or no text is skipped too.
    from pathlib import Path

    from vfc import claims as claims_module
    from vfc.report import SKIP_REASONS

    items = [
        {"text": "Men walked on Mars.", "transcript_span": "on Mars"},
        {"text": "Twelve astronauts landed.", "transcript_span": "twelve astronauts"},
        {"text": "NASA landed on the Moon."},
        {"transcript_span": "NASA landed"},
    ]
    skipped: list[dict] = []
    # TRANSCRIPT has no timed words, so a found quote without a time is skipped.
    parse_claims(json.dumps({"claims": items}), TRANSCRIPT, skipped=skipped)
    reasons = {entry["reason"]: entry["text"] for entry in skipped}
    codes = {
        value
        for name, value in vars(claims_module).items()
        if name.startswith("SKIP_") and isinstance(value, str)
    }
    assert set(reasons) == codes == set(SKIP_REASONS)
    assert reasons[claims_module.SKIP_NO_TEXT] == "NASA landed"

    root = Path(__file__).resolve().parents[1]
    skill = (root / "skills" / "fact-check-video" / "SKILL.md").read_text(encoding="utf-8")
    line = skill.split("`skipped_claims` lists ", 1)[1].split("; name them.", 1)[0]
    for code in codes:
        assert f"`{code}` (" in line
    assert "`quote_not_found` (the quoted words are not in the transcript)" in line
    assert "`no_quote` (the model gave no quote from the transcript)" in line
    assert "`no_text` (the model gave a quote but no claim, so `text` is that quote)" in line
    assert "because their quote or time was not found" not in skill


def test_readme_names_what_the_page_quote_check_folds():
    # The README once said only whitespace is folded; quotes, dashes, NFKC
    # forms and words broken at a line end are folded too, case is not.
    from pathlib import Path

    from vfc.quotes import quote_in_page

    page = (
        "He said “it’s 3–4 km”. Ofﬁcial­ data "
        "is sus-\ntainable and well-\nknown, ＡＢＣ says."
    )
    assert quote_in_page('He said "it\'s 3-4 km".   Official data', page)
    assert quote_in_page("sustainable", page)
    assert quote_in_page("well-known", page)
    assert quote_in_page("ABC says", page)
    assert not quote_in_page("he said", page)
    assert not quote_in_page("tainable", page)

    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    note = readme.split("dropped in code when they are not present (", 1)[1].split(")", 1)[0]
    for part in (
        "runs of whitespace",
        "curly and straight quote marks",
        "the kind of hyphen, dash or minus sign",
        "non-breaking spaces, soft hyphens and zero-width characters",
        "compatibility forms under Unicode NFKC",
    ):
        assert part in note
    assert "whitespace is folded; the words must still match" not in readme
    tail = readme.split("such as full-width letters or the `ﬁ` ligature; ", 1)[1].split(".", 1)[0]
    assert "split by a hyphen at a line end" in tail
    assert "with its hyphen for a compound such as `well-known`" in tail
    assert "capital letters and the words must still match" in tail
    assert "start and end on whole words of the page)" in tail

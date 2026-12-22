"""Command-line entry point for vfc."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from vfc import __version__
from vfc.claims import ClaimsParseError
from vfc.display import show_message, show_path
from vfc.errors import ServiceError
from vfc.llm import default_model
from vfc.pipeline import run
from vfc.report import summary_line
from vfc.transcribe import normalize_url


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vfc",
        description="Fact-check claims spoken in a video or audio file.",
    )
    parser.add_argument("input", help="YouTube or other URL, or a local video/audio file")
    parser.add_argument(
        "-o",
        "--output",
        default="vfc-out",
        help="directory for report.html, report.md, and report.json (default: vfc-out)",
    )
    parser.add_argument(
        "--cache",
        default=".vfc-cache",
        help="cache directory for transcripts, searches, pages, and model replies "
        "(default: .vfc-cache)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "chat model name for the chosen provider (default: "
            f"{default_model('openai')} for OpenAI, {default_model('anthropic')} for Anthropic)"
        ),
    )
    parser.add_argument(
        "--provider",
        choices=("openai", "anthropic"),
        default=None,
        help="LLM provider (default: openai if OPENAI_API_KEY is set, else anthropic if "
        "ANTHROPIC_API_KEY is set; with neither a run stops and asks for a key)",
    )
    parser.add_argument(
        "--max-claims",
        type=int,
        default=8,
        help="maximum number of factual claims to check (default: 8)",
    )
    parser.add_argument(
        "--search",
        choices=("tavily", "brave", "duckduckgo"),
        default=None,
        help="search backend (default: tavily if TAVILY_API_KEY is set, else brave if "
        "BRAVE_API_KEY or BRAVE_SEARCH_API_KEY is set; duckduckgo only with this flag "
        "or VFC_ALLOW_DDG=1)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print estimated API and search calls without running them",
    )
    parser.add_argument("--version", action="version", version=f"vfc {__version__}")
    return parser


def _expand_home(args: argparse.Namespace) -> None:
    """Turn a leading ~ into the home folder in path arguments.

    A shell does this for unquoted paths, but not for quoted ones or on
    Windows shells, where vfc would otherwise make a folder named "~".
    Only ~ is expanded, not $VARS, and a URL input is left as it is.
    """
    args.output = os.path.expanduser(args.output)
    args.cache = os.path.expanduser(args.cache)
    if normalize_url(args.input) is None:
        args.input = os.path.expanduser(args.input)


def _print_any_text() -> None:
    """Let stdout write text its encoding has no letter for.

    Piped to a file, stdout uses the locale's encoding: the ANSI code page
    on Windows, often ASCII for a service. A "Report:" line with an -o such
    as "報告", or a dry run with such a --model, then ended in a traceback,
    after a real run had already paid for every call. Such letters are
    written as \\u escapes instead, as Python already does on stderr.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        try:
            reconfigure(errors="backslashreplace")
        except (ValueError, OSError):
            pass


def _quiet_stdout() -> None:
    """Send the rest of stdout to nowhere once its reader has gone.

    Python flushes stdout once more at exit, and that flush into a closed
    pipe printed "Exception ignored ... BrokenPipeError" and set status 120.
    """
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
    except (OSError, ValueError, AttributeError):
        # No real file behind stdout: replace the object instead.
        sys.stdout = open(os.devnull, "w")


def _flush_stdout() -> None:
    # Under pythonw.exe on Windows there is no stdout: sys.stdout is None,
    # print() writes nowhere, and a flush would end in AttributeError.
    if sys.stdout is not None:
        sys.stdout.flush()


def main(argv: list[str] | None = None) -> None:
    try:
        _main(argv)
        # Lines still in the buffer go out now, so a closed pipe is seen here.
        _flush_stdout()
    except SystemExit as exc:
        # --help and --version end here with status 0 and their text still
        # in the buffer. Flushed at exit into a closed pipe, it printed
        # "Exception ignored ... BrokenPipeError" and set status 120.
        if exc.code in (0, None):
            try:
                _flush_stdout()
            except BrokenPipeError:
                _quiet_stdout()
        raise
    except BrokenPipeError:
        # `vfc ... | head -1` closes the pipe after the first line. The run
        # itself is done (reports written, or the dry run counted), so it
        # ends quietly, as it would had the reader kept reading.
        _quiet_stdout()


def _main(argv: list[str] | None) -> None:
    args = build_parser().parse_args(argv)
    _print_any_text()
    if args.max_claims < 1:
        raise SystemExit("--max-claims must be at least 1")
    # An empty input, as from an unset "$URL", would be read as the current
    # folder ("" is "." to pathlib) and refused as a folder with no name.
    if not args.input.strip():
        raise SystemExit("No input given: pass a video URL or a video or audio file.")
    # Likewise an empty -o or --cache, as from an unset "$OUT": as "." it
    # replaced a report.md in the current folder or filled it with cache folders.
    for flag, value, default in (("-o", args.output, "vfc-out"), ("--cache", args.cache, ".vfc-cache")):
        if not value.strip():
            raise SystemExit(
                f"No folder given for {flag}: pass a folder, or leave {flag} out to use {default}."
            )
    _expand_home(args)
    out_dir = Path(args.output)
    try:
        report = run(
            args.input,
            out_dir=out_dir,
            cache_dir=Path(args.cache),
            model=args.model,
            provider=args.provider,
            max_claims=args.max_claims,
            dry_run=args.dry_run,
            search_choice=args.search,
        )
    except ClaimsParseError:
        raise SystemExit(
            "The model's list of claims could not be read, so no claims were checked."
        ) from None
    except ServiceError as exc:
        raise SystemExit(str(exc)) from None
    except SystemExit as exc:
        # Messages such as "file not found: <path>" quote the input, -o or
        # --cache path, where a bidi control could disguise the name.
        if isinstance(exc.code, str):
            raise SystemExit(show_message(exc.code)) from None
        raise
    except KeyboardInterrupt:
        # Python would print a traceback through the download, transcription
        # or HTTP code. Status 130 is what shells report for Ctrl-C.
        print("Stopped by Ctrl-C.", file=sys.stderr)
        raise SystemExit(130) from None
    if args.dry_run:
        return
    # Say what was found and where, so a finished run is not silent.
    print(show_message(summary_line(report)))
    # The -o path is typed by the user or a script, so an escape code, a
    # bidi control or a line break in it is shown as it is in error messages.
    report_path = show_path(out_dir / "report.html")
    print(f"Report: {report_path} (also report.md and report.json)")


if __name__ == "__main__":
    main()

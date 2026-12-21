"""Command-line entry point for vfc."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from vfc import __version__
from vfc.claims import ClaimsParseError
from vfc.display import show_controls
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
        help="LLM provider (default: openai if OPENAI_API_KEY is set, else anthropic)",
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
        help="search backend (default: Tavily, else Brave; DuckDuckGo only with this flag or VFC_ALLOW_DDG=1)",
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


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    if args.max_claims < 1:
        raise SystemExit("--max-claims must be at least 1")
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
    except KeyboardInterrupt:
        # Python would print a traceback through the download, transcription
        # or HTTP code. Status 130 is what shells report for Ctrl-C.
        print("Stopped by Ctrl-C.", file=sys.stderr)
        raise SystemExit(130) from None
    if args.dry_run:
        return
    # Say what was found and where, so a finished run is not silent.
    print(show_controls(summary_line(report)))
    print(f"Report: {out_dir / 'report.html'} (also report.md and report.json)")


if __name__ == "__main__":
    main()

"""Command-line entry point for Thrums."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from thrums import __version__
from thrums.io.native import DraftFormatError, load
from thrums.textview import TextMode, render_draft

EXIT_OK = 0
EXIT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="thrums",
        description="Thrums: design handweaving drafts.",
    )
    parser.add_argument("--version", action="version", version=f"thrums {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    show = sub.add_parser("show", help="print a draft's quadrants and drawdown as text")
    show.add_argument("file", type=Path, metavar="FILE", help="a .thrums draft")
    show.add_argument(
        "--mode",
        choices=[m.value for m in TextMode],
        default=TextMode.ASCII.value,
        help="ascii: X and . (default); ink: solid blocks and dots",
    )
    return parser


def _cmd_show(args: argparse.Namespace) -> int:
    try:
        draft = load(args.file)
    except DraftFormatError as exc:
        print(f"thrums: {exc}", file=sys.stderr)
        return EXIT_ERROR
    sys.stdout.write(render_draft(draft, TextMode(args.mode)))
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    if args.command == "show":
        return _cmd_show(args)
    parser.error(f"unknown command {args.command!r}")  # pragma: no cover


if __name__ == "__main__":
    raise SystemExit(main())

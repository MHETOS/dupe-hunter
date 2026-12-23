"""Command-line interface. Dry-run by design: there is no delete option."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import DEFAULT_EXCLUDE_DIRS, find_duplicates
from .report import render_csv, render_json, render_text

EXIT_OK = 0
EXIT_DUPLICATES = 1
EXIT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dupe-hunter",
        description=(
            "Find duplicate files by size + hash and print a dry-run report. "
            "dupe-hunter never deletes, moves, or modifies files."
        ),
    )
    parser.add_argument("paths", nargs="+", help="files or directories to scan")
    parser.add_argument(
        "--format",
        choices=("text", "json", "csv"),
        default="text",
        help="report format (default: text)",
    )
    parser.add_argument(
        "--output",
        "-o",
        metavar="FILE",
        help="write the report to FILE instead of stdout",
    )
    parser.add_argument(
        "--min-size",
        type=int,
        default=1,
        metavar="BYTES",
        help="ignore files smaller than BYTES (default: 1)",
    )
    parser.add_argument(
        "--include-empty",
        action="store_true",
        help="also report zero-byte files as duplicates of each other",
    )
    parser.add_argument(
        "--include-hidden",
        action="store_true",
        help="include hidden files and directories",
    )
    parser.add_argument(
        "--follow-symlinks",
        action="store_true",
        help="hash symlinked files too (symlinked directories are never entered)",
    )
    parser.add_argument(
        "--ext",
        action="append",
        default=[],
        metavar="EXT",
        help="only scan this extension, e.g. --ext .pdf (repeatable)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="DIRNAME",
        help="extra directory name to skip (repeatable; .git, node_modules, "
        "__pycache__, .venv, venv are always skipped)",
    )
    parser.add_argument(
        "--algorithm",
        default="sha256",
        choices=("sha256", "sha1", "md5", "blake2b"),
        help="hash algorithm for content comparison (default: sha256)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    roots = [Path(p) for p in args.paths]
    missing = [str(p) for p in roots if not p.exists()]
    if missing:
        print(f"dupe-hunter: path does not exist: {', '.join(missing)}", file=sys.stderr)
        return EXIT_ERROR

    result = find_duplicates(
        roots,
        min_size=args.min_size,
        include_empty=args.include_empty,
        include_hidden=args.include_hidden,
        follow_symlinks=args.follow_symlinks,
        exclude_dirs=set(DEFAULT_EXCLUDE_DIRS) | set(args.exclude),
        extensions=args.ext or None,
        algorithm=args.algorithm,
    )

    render = {"text": render_text, "json": render_json, "csv": render_csv}[args.format]
    report = render(result)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
        print(f"Report written to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(report)

    return EXIT_DUPLICATES if result.groups else EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

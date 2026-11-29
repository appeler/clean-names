"""Command-line interface for clean-names."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from clean_names import __version__
from clean_names.core import process_name_list

DEFAULT_OUTPUT = "sample_output.csv"


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="clean-names",
        description="Clean, parse, and deduplicate a CSV column of dirty human names.",
    )
    parser.add_argument(
        "infile",
        help="Input CSV file path.",
    )
    parser.add_argument(
        "-o",
        "--out",
        dest="outfile",
        default=DEFAULT_OUTPUT,
        help=f"Output CSV file path (default: {DEFAULT_OUTPUT}).",
    )
    parser.add_argument(
        "-c",
        "--column",
        dest="column",
        default="Name",
        help="Column name in the CSV containing names (default: Name).",
    )
    parser.add_argument(
        "-a",
        "--all",
        action="store_true",
        dest="include_all",
        default=False,
        help="Export all names without deduplicating.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    args = build_parser().parse_args(argv)
    process_name_list(
        infile=args.infile,
        outfile=args.outfile,
        col=args.column,
        include_all=args.include_all,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

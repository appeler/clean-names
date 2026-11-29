"""Core name cleaning, parsing, and CSV processing functions."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from clean_names.hygiene import HygieneResult, normalize_raw_name
from clean_names.hypocorisms import (
    DEFAULT_HYPOCORISMS,
    HypocorismTable,
)
from clean_names.models import CleanedName
from clean_names.parsers import ParserBackend, resolve_parser

OUTPUT_COLUMNS = [
    "uniqid",
    "FirstName",
    "MiddleInitial/Name",
    "LastName",
    "RomanNumeral",
    "Title",
    "Suffix",
]


def clean_name(
    raw_name: str,
    *,
    parser: str | ParserBackend = "nameparser",
    split_joint: bool = True,
) -> list[CleanedName]:
    """Parse and normalize a raw name string into one or more CleanedName records."""
    backend = resolve_parser(parser)
    items = [
        h
        for h in normalize_raw_name(raw_name, split_joint=split_joint)
        if not h.is_placeholder and h.cleaned
    ]
    if not items:
        return []
    return backend.parse_batch(items)


def clean_names(
    raw_names: Iterable[str],
    *,
    parser: str | ParserBackend = "nameparser",
    split_joint: bool = True,
) -> list[list[CleanedName]]:
    """Batch-clean an iterable of raw name strings in input order.

    Runs pre-parse hygiene across all inputs first, then sends all non-placeholder
    slices to ``backend.parse_batch`` in one batch (preserving GPU/LLM batching).
    """
    backend = resolve_parser(parser)
    flat_items: list[HygieneResult] = []
    counts: list[int] = []

    for raw in raw_names:
        items = [
            h
            for h in normalize_raw_name(raw, split_joint=split_joint)
            if not h.is_placeholder and h.cleaned
        ]
        counts.append(len(items))
        flat_items.extend(items)

    parsed_flat = backend.parse_batch(flat_items) if flat_items else []

    grouped: list[list[CleanedName]] = []
    offset = 0
    for count in counts:
        grouped.append(parsed_flat[offset : offset + count])
        offset += count
    return grouped


def process_name_list(
    infile: str | Path,
    outfile: str | Path | None = None,
    col: str = "Name",
    include_all: bool = False,
    *,
    parser: str | ParserBackend = "nameparser",
    split_joint: bool = True,
    canonicalize_nicknames: bool = False,
    hypocorisms: HypocorismTable = DEFAULT_HYPOCORISMS,
) -> list[dict[str, str | int]]:
    """Read a CSV file, parse and clean names, and optionally write results to CSV."""
    in_path = Path(infile)
    with in_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or col not in reader.fieldnames:
            raise KeyError(f"Column {col!r} not found in {in_path}")
        input_rows = list(reader)
        source_columns = [c for c in reader.fieldnames if c not in OUTPUT_COLUMNS]
        fieldnames = [*source_columns, *OUTPUT_COLUMNS]

    parsed_groups = clean_names(
        (row.get(col) or "" for row in input_rows),
        parser=parser,
        split_joint=split_joint,
    )

    seen: set[tuple[str, str, str]] = set()
    rows_out: list[dict[str, str | int]] = []
    rowid = 0

    for row, cleaned_list in zip(input_rows, parsed_groups, strict=True):
        for cleaned in cleaned_list:
            key = cleaned.dedup_key
            if canonicalize_nicknames:
                key = (hypocorisms.canonicalize(key[0]).lower(), key[1], key[2])
            if include_all or key not in seen:
                seen.add(key)
                rowid += 1
                out_row: dict[str, str | int] = {
                    **{c: row[c] for c in source_columns},
                    "uniqid": rowid,
                    **cleaned.to_output_dict(),
                }
                rows_out.append(out_row)

    if outfile is not None:
        out_path = Path(outfile)
        with out_path.open("w", encoding="utf-8", newline="") as of:
            writer = csv.DictWriter(of, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows_out)

    return rows_out

"""Core name cleaning, parsing, and CSV processing functions."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from itertools import islice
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


def _parse_unique(
    items: list[HygieneResult],
    backend: ParserBackend,
) -> list[CleanedName]:
    """Deduplicate identical HygieneResults before calling backend.parse_batch.

    Avoids re-parsing repeated raw names (and avoids paying twice on ML/LLM
    backends when identical strings recur in a batch).
    """
    if not items:
        return []
    unique_items: list[HygieneResult] = []
    index_by_item: dict[HygieneResult, int] = {}
    positions: list[int] = []

    for item in items:
        idx = index_by_item.get(item)
        if idx is None:
            idx = len(unique_items)
            index_by_item[item] = idx
            unique_items.append(item)
        positions.append(idx)

    unique_parsed = backend.parse_batch(unique_items)
    return [unique_parsed[idx] for idx in positions]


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
    return _parse_unique(items, backend)


def clean_names(
    raw_names: Iterable[str],
    *,
    parser: str | ParserBackend = "nameparser",
    split_joint: bool = True,
) -> list[list[CleanedName]]:
    """Batch-clean an iterable of raw name strings in input order.

    Runs pre-parse hygiene across all inputs first, deduplicates identical
    normalized inputs so each unique string is parsed once, then reconstructs
    results in input order.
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

    parsed_flat = _parse_unique(flat_items, backend)

    grouped: list[list[CleanedName]] = []
    offset = 0
    for count in counts:
        grouped.append(parsed_flat[offset : offset + count])
        offset += count
    return grouped


def iter_clean_csv(
    infile: str | Path,
    col: str = "Name",
    include_all: bool = False,
    *,
    parser: str | ParserBackend = "nameparser",
    split_joint: bool = True,
    canonicalize_nicknames: bool = False,
    hypocorisms: HypocorismTable = DEFAULT_HYPOCORISMS,
    chunk_size: int = 10_000,
) -> Iterator[dict[str, str | int]]:
    """Stream-clean a CSV file in bounded-memory chunks, yielding output rows."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")

    backend = resolve_parser(parser)
    in_path = Path(infile)
    seen: set[tuple[str, str, str]] = set()
    rowid = 0

    with in_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or col not in reader.fieldnames:
            raise KeyError(f"Column {col!r} not found in {in_path}")
        source_columns = [c for c in reader.fieldnames if c not in OUTPUT_COLUMNS]

        while True:
            chunk = list(islice(reader, chunk_size))
            if not chunk:
                break
            parsed_groups = clean_names(
                (row.get(col) or "" for row in chunk),
                parser=backend,
                split_joint=split_joint,
            )
            for row, cleaned_list in zip(chunk, parsed_groups, strict=True):
                for cleaned in cleaned_list:
                    key = cleaned.dedup_key
                    if canonicalize_nicknames:
                        key = (
                            hypocorisms.canonicalize(key[0]).lower(),
                            key[1],
                            key[2],
                        )
                    if include_all or key not in seen:
                        seen.add(key)
                        rowid += 1
                        yield {
                            **{c: row[c] for c in source_columns},
                            "uniqid": rowid,
                            **cleaned.to_output_dict(),
                        }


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
    chunk_size: int = 10_000,
) -> list[dict[str, str | int]]:
    """Read a CSV file, parse and clean names, and optionally write results to CSV."""
    in_path = Path(infile)
    with in_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or col not in reader.fieldnames:
            raise KeyError(f"Column {col!r} not found in {in_path}")
        source_columns = [c for c in reader.fieldnames if c not in OUTPUT_COLUMNS]
        fieldnames = [*source_columns, *OUTPUT_COLUMNS]

    row_iter = iter_clean_csv(
        infile=in_path,
        col=col,
        include_all=include_all,
        parser=parser,
        split_joint=split_joint,
        canonicalize_nicknames=canonicalize_nicknames,
        hypocorisms=hypocorisms,
        chunk_size=chunk_size,
    )

    rows_out: list[dict[str, str | int]] = []
    if outfile is not None:
        out_path = Path(outfile)
        with out_path.open("w", encoding="utf-8", newline="") as of:
            writer = csv.DictWriter(of, fieldnames=fieldnames)
            writer.writeheader()
            for out_row in row_iter:
                writer.writerow(out_row)
                rows_out.append(out_row)
    else:
        rows_out = list(row_iter)

    return rows_out

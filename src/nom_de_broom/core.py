"""Core name cleaning, parsing, and streaming CSV functions."""

import csv
from collections.abc import Iterable, Iterator
from dataclasses import replace
from itertools import islice
from pathlib import Path

from nom_de_broom.hygiene import HygieneResult, normalize_raw_name
from nom_de_broom.hypocorisms import HypocorismTable, get_hypocorism_table
from nom_de_broom.models import CleanedName
from nom_de_broom.parsers import ParserBackend, resolve_parser

OUTPUT_COLUMNS = [
    "uniqid",
    "FirstName",
    "MiddleInitial/Name",
    "LastName",
    "RomanNumeral",
    "Title",
    "Suffix",
]


def _relative_headers(source_columns: list[str]) -> dict[str, str]:
    """Keep existing CSV columns, including a separately recorded relative."""
    names = {}
    for key in ("Relation", "Relative"):
        column = key
        while column in source_columns:
            column = "Parsed" + column
        names[key] = column
    return names


def _parse_unique(
    items: list[HygieneResult],
    backend: ParserBackend,
) -> list[CleanedName]:
    """Deduplicate identical parse inputs before calling backend.parse_batch.

    Keys on ``(item.cleaned, item.last_only)`` so variants that differ only in
    raw spacing or annotations are parsed (and billed on ML/LLM backends) once,
    while preserving each input's own nicknames, annotations, and org flag.
    """
    if not items:
        return []
    unique_items: list[HygieneResult] = []
    index_by_key: dict[tuple[str, bool], int] = {}
    positions: list[int] = []

    for item in items:
        key = (item.cleaned, item.last_only)
        idx = index_by_key.get(key)
        if idx is None:
            idx = len(unique_items)
            index_by_key[key] = idx
            unique_items.append(item)
        positions.append(idx)

    unique_parsed = backend.parse_batch(unique_items)
    results: list[CleanedName] = []
    for item, idx in zip(items, positions, strict=True):
        base = unique_parsed[idx]
        if (
            item.nicknames == unique_items[idx].nicknames
            and item.annotations == unique_items[idx].annotations
            and item.is_organization == unique_items[idx].is_organization
        ):
            result = base
        else:
            result = replace(
                base,
                nickname=", ".join(item.nicknames),
                annotations=item.annotations,
                is_organization=item.is_organization,
            )
        if (result.relation, result.relative) != (item.relation, item.relative):
            result = replace(result, relation=item.relation, relative=item.relative)
        results.append(result)
    return results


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
    hypocorisms: HypocorismTable | None = None,
    chunk_size: int = 10_000,
) -> Iterator[dict[str, str | int]]:
    """Stream-clean a CSV file in bounded-memory chunks, yielding output rows."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")

    backend = resolve_parser(parser)
    table = (
        (hypocorisms if hypocorisms is not None else get_hypocorism_table())
        if canonicalize_nicknames
        else None
    )
    in_path = Path(infile)
    seen: set[tuple[str, str, str, str, str]] = set()
    rowid = 0

    with in_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or col not in reader.fieldnames:
            raise KeyError(f"Column {col!r} not found in {in_path}")
        source_columns = [c for c in reader.fieldnames if c not in OUTPUT_COLUMNS]

        relative_headers = _relative_headers(source_columns)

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
                    if not include_all:
                        key = cleaned.dedup_key
                        if table is not None:
                            key = (table.canonicalize(key[0]).lower(), *key[1:])
                        if key in seen:
                            continue
                        seen.add(key)
                    rowid += 1
                    parsed = cleaned.to_output_dict()
                    yield {
                        **{c: row.get(c) or "" for c in source_columns},
                        "uniqid": rowid,
                        **{relative_headers.get(k, k): v for k, v in parsed.items()},
                    }


def clean_csv(
    infile: str | Path,
    outfile: str | Path,
    col: str = "Name",
    include_all: bool = False,
    *,
    parser: str | ParserBackend = "nameparser",
    split_joint: bool = True,
    canonicalize_nicknames: bool = False,
    hypocorisms: HypocorismTable | None = None,
    chunk_size: int = 10_000,
) -> int:
    """Stream-clean a CSV file directly to ``outfile`` in bounded memory.

    Args:
        infile: Path to the input CSV file.
        outfile: Path to write the cleaned CSV file (must differ from ``infile``).
        col: Column name in ``infile`` containing raw names.
        include_all: If ``True``, keep duplicate names instead of deduplicating.
        parser: Parser backend name or instance.
        split_joint: If ``True``, split joint names like ``"John & Jane Smith"``.
        canonicalize_nicknames: If ``True``, canonicalize unambiguous nicknames
            when deduplicating.
        hypocorisms: Optional custom ``HypocorismTable`` (defaults to the
            packaged English/Spanish table when ``canonicalize_nicknames=True``).
        chunk_size: Number of CSV rows buffered per batch.

    Returns:
        Number of cleaned rows written to ``outfile``.

    Raises:
        KeyError: If ``col`` is not present in ``infile``.
        ValueError: If ``chunk_size < 1`` or ``infile`` and ``outfile`` resolve
            to the same file.
    """
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")

    in_path = Path(infile)
    out_path = Path(outfile)
    if in_path.resolve() == out_path.resolve():
        raise ValueError("infile and outfile must be different paths")

    with in_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or col not in reader.fieldnames:
            raise KeyError(f"Column {col!r} not found in {in_path}")
        source_columns = [c for c in reader.fieldnames if c not in OUTPUT_COLUMNS]
        fieldnames = [
            *source_columns,
            *OUTPUT_COLUMNS,
            *_relative_headers(source_columns).values(),
        ]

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

    written = 0
    with out_path.open("w", encoding="utf-8", newline="") as of:
        writer = csv.DictWriter(of, fieldnames=fieldnames)
        writer.writeheader()
        for out_row in row_iter:
            writer.writerow(out_row)
            written += 1

    return written

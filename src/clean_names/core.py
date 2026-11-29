"""Core name cleaning, parsing, and CSV processing functions."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

import nameparser

ROMAN_NUMERALS = frozenset(
    {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
)
_RE_STD_SUFFIX = re.compile(r"\b(JR|SR|PHD)\b(?!\.)", flags=re.IGNORECASE)
_RE_PARENS = re.compile(r"\s*\([^)]*\)\s*")
_RE_QUOTES = re.compile(r"""\s*(['"]).*?\1\s*""")
_RE_JOINT_SPLIT = re.compile(r"[&/]")
_ADHOC_FIRST_TITLES = frozenset({"POPE", "BARON", "MAHDI"})

OUTPUT_COLUMNS = [
    "uniqid",
    "FirstName",
    "MiddleInitial/Name",
    "LastName",
    "RomanNumeral",
    "Title",
    "Suffix",
]


@dataclass(frozen=True, slots=True)
class CleanedName:
    """Structured components extracted from a raw name string."""

    first: str
    middle: str
    last: str
    roman_numeral: str = ""
    title: str = ""
    suffix: str = ""

    @property
    def dedup_key(self) -> tuple[str, str, str]:
        """Case-insensitive deduplication key matching historical behavior."""
        last_key = (
            f"{self.last.lower()} {self.roman_numeral.lower()}".strip()
            if self.roman_numeral
            else self.last.lower()
        )
        return (self.first.lower(), self.middle.lower(), last_key)

    def to_output_dict(self) -> dict[str, str]:
        """Format parsed components into the historical CSV output columns."""
        return {
            "FirstName": self.first.upper(),
            "MiddleInitial/Name": self.middle.upper(),
            "LastName": self.last,
            "RomanNumeral": self.roman_numeral.upper(),
            "Title": self.title.upper(),
            "Suffix": self.suffix.upper(),
        }


def _standardize_middle(middle: str) -> str:
    tokens = []
    for token in middle.split():
        if len(token) == 1 and token.isalpha():
            tokens.append(f"{token}.")
        else:
            tokens.append(token)
    return " ".join(tokens)


def clean_name(raw_name: str) -> list[CleanedName]:
    """Parse and normalize a raw name string into one or more CleanedName records."""
    results: list[CleanedName] = []
    for part in _RE_JOINT_SPLIT.split(raw_name):
        cleaned = _RE_PARENS.sub(" ", part)
        cleaned = _RE_QUOTES.sub(" ", cleaned).strip()
        if not cleaned:
            continue

        parsed = nameparser.parse(cleaned)
        first = parsed.given
        middle = parsed.middle
        last = parsed.family
        title = parsed.title
        roman = ""

        suffix_parts: list[str] = []
        for token in parsed.suffix.split(","):
            stripped = token.strip()
            if not stripped:
                continue
            if stripped.upper() in ROMAN_NUMERALS:
                roman = stripped.upper()
            else:
                suffix_parts.append(stripped)
        suffix = ", ".join(suffix_parts)

        if middle:
            middle_tokens = middle.split()
            trailing = middle_tokens[-1].strip().rstrip(".")
            if len(middle_tokens) > 1 and trailing.upper() in ROMAN_NUMERALS:
                roman = trailing.upper()
                middle = " ".join(middle_tokens[:-1])
            elif trailing.lower() in {"mr", "ms"}:
                title = trailing
                middle = " ".join(middle_tokens[:-1])

        if title.upper() in _ADHOC_FIRST_TITLES:
            first = f"{title} {first}".strip()
            title = ""

        if suffix:
            suffix = _RE_STD_SUFFIX.sub(r"\1.", suffix).strip()

        middle = _standardize_middle(middle)

        results.append(
            CleanedName(
                first=first,
                middle=middle,
                last=last,
                roman_numeral=roman,
                title=title,
                suffix=suffix,
            )
        )
    return results


def process_name_list(
    infile: str | Path,
    outfile: str | Path | None = None,
    col: str = "Name",
    include_all: bool = False,
) -> list[dict[str, str | int]]:
    """Read a CSV file, parse and clean names, and optionally write results to CSV."""
    in_path = Path(infile)
    seen: set[tuple[str, str, str]] = set()
    rows_out: list[dict[str, str | int]] = []

    with in_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return []
        if col not in reader.fieldnames:
            raise KeyError(f"Column {col!r} not found in {in_path}")

        fieldnames = [*reader.fieldnames, *OUTPUT_COLUMNS]
        rowid = 0
        for row in reader:
            raw_value = row.get(col) or ""
            for cleaned in clean_name(raw_value):
                key = cleaned.dedup_key
                if include_all or key not in seen:
                    seen.add(key)
                    rowid += 1
                    out_row: dict[str, str | int] = {
                        **row,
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

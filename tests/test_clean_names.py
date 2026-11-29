"""Tests for clean_names parsing, CSV processing, and CLI."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from clean_names import CleanedName, clean_name, iter_clean_csv, process_name_list
from clean_names.cli import main

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_clean_name_basic_comma_format() -> None:
    result = clean_name("HALL, GUS")
    assert result == [
        CleanedName(
            first="GUS",
            middle="",
            last="HALL",
            census_last="HALL",
            surname_parts=("HALL",),
        )
    ]


def test_clean_name_middle_initial_and_suffix() -> None:
    result = clean_name("BROWN, EDMUND G JR")
    assert result == [
        CleanedName(
            first="EDMUND",
            middle="G.",
            last="BROWN",
            suffix="JR.",
            census_last="BROWN",
            surname_parts=("BROWN",),
        )
    ]


def test_clean_name_strips_parentheticals_and_quotes() -> None:
    result = clean_name('Smith, John "Johnny" (Rep.)')
    assert len(result) == 1
    assert result[0].first == "John"
    assert result[0].last == "Smith"


def test_clean_name_splits_joint_names() -> None:
    result = clean_name("Jane Doe & John Smith")
    assert [(r.first, r.last) for r in result] == [
        ("Jane", "Doe"),
        ("John", "Smith"),
    ]


def test_clean_name_roman_numeral() -> None:
    result = clean_name("George Bush III")
    assert len(result) == 1
    assert result[0].first == "George"
    assert result[0].last == "Bush"
    assert result[0].roman_numeral == "III"


def test_clean_name_empty_input() -> None:
    assert clean_name("   ") == []


def test_clean_name_suffix_before_given_in_comma_format() -> None:
    res = clean_name("SMITH, JR., JOHN")[0]
    assert (res.first, res.middle, res.last, res.suffix) == (
        "JOHN",
        "",
        "SMITH",
        "JR.",
    )

    res2 = clean_name("SMITH, JR, JOHN A")[0]
    assert (res2.first, res2.middle, res2.last, res2.suffix) == (
        "JOHN",
        "A.",
        "SMITH",
        "JR.",
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("John Smith Jr III", ("JOHN", "", "Smith", "III", "", "JR.")),
        ("JOHN SMITH MR", ("JOHN", "", "SMITH", "", "MR", "")),
        ("JR., WILLIAM PASCRELL", ("WILLIAM", "", "PASCRELL", "", "", "JR.")),
        ("Nguyen Thi Vi", ("NGUYEN", "THI", "Vi", "", "", "")),
    ],
)
def test_clean_name_search_names_parity_cases(
    raw: str, expected: tuple[str, str, str, str, str, str]
) -> None:
    res = clean_name(raw)[0]
    assert (
        res.first.upper(),
        res.middle.upper(),
        res.last,
        res.roman_numeral.upper(),
        res.title.upper(),
        res.suffix.upper(),
    ) == expected


def test_process_name_list_matches_dime_fixture(tmp_path: Path) -> None:
    sample_in = FIXTURES_DIR / "dime_candidates_input.csv"
    sample_expected = FIXTURES_DIR / "dime_candidates_expected.csv"
    out_file = tmp_path / "out.csv"

    rows = process_name_list(sample_in, outfile=out_file, col="Name")
    assert len(rows) == 9

    with sample_expected.open(encoding="utf-8", newline="") as f:
        expected_rows = list(csv.DictReader(f))
    with out_file.open(encoding="utf-8", newline="") as f:
        actual_rows = list(csv.DictReader(f))

    assert len(actual_rows) == len(expected_rows)
    check_cols = [
        "uniqid",
        "FirstName",
        "MiddleInitial/Name",
        "LastName",
        "RomanNumeral",
        "Title",
        "Suffix",
    ]
    for actual, expected in zip(actual_rows, expected_rows, strict=True):
        for col in check_cols:
            assert actual[col] == expected[col], (
                f"Mismatch on {col}: {actual} vs {expected}"
            )


def test_process_name_list_deduplicates_by_default(tmp_path: Path) -> None:
    infile = tmp_path / "dups.csv"
    infile.write_text(
        'Name\n"HALL, GUS"\nGus Hall\n"UDALL, MORRIS K."\n', encoding="utf-8"
    )

    deduped = process_name_list(infile)
    assert len(deduped) == 2

    all_rows = process_name_list(infile, include_all=True)
    assert len(all_rows) == 3


def test_process_name_list_missing_column_raises(tmp_path: Path) -> None:
    infile = tmp_path / "bad.csv"
    infile.write_text("Other\nHALL, GUS\n", encoding="utf-8")

    with pytest.raises(KeyError, match="Name"):
        process_name_list(infile)


def test_cli_end_to_end(tmp_path: Path) -> None:
    out_file = tmp_path / "cli_out.csv"
    exit_code = main(
        [str(FIXTURES_DIR / "dime_candidates_input.csv"), "-o", str(out_file)]
    )
    assert exit_code == 0
    assert out_file.exists()
    with out_file.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 9
    assert rows[0]["FirstName"] == "GUS"
    assert rows[0]["LastName"] == "HALL"


def test_iter_clean_csv_streams_chunks_and_deduplicates_across_boundaries(
    tmp_path: Path,
) -> None:
    infile = tmp_path / "chunked.csv"
    infile.write_text(
        'Name\n"HALL, GUS"\n"UDALL, MORRIS K."\nGus Hall\n"COMMONER, BARRY"\n',
        encoding="utf-8",
    )
    rows = list(iter_clean_csv(infile, chunk_size=2))
    assert [r["uniqid"] for r in rows] == [1, 2, 3]
    assert [r["LastName"] for r in rows] == ["HALL", "UDALL", "COMMONER"]

    with pytest.raises(ValueError, match="chunk_size"):
        list(iter_clean_csv(infile, chunk_size=0))

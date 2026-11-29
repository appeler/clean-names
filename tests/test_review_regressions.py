"""Regression tests for pre-release independent review findings."""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from clean_names import (
    LLMParserBackend,
    ParsernaamBackend,
    clean_name,
    clean_names,
    load_hypocorism_table,
    process_name_list,
    split_hybrid_surname,
)


def test_parsernaam_reads_prob_key() -> None:
    def fake_model(names: Sequence[str]) -> list[Mapping[str, Any]]:
        return [{"name": n, "type": "last_first", "prob": 0.977} for n in names]

    backend = ParsernaamBackend(ml_threshold=0.8, parse_fn=fake_model)
    res = clean_names(["Smith John"], parser=backend)[0][0]
    assert (res.first, res.last) == ("John", "Smith")
    assert res.parser_used == "parsernaam"
    assert res.model_score == pytest.approx(0.977)


def test_canonicalize_nicknames_preserves_non_latin_names(tmp_path: Path) -> None:
    infile = tmp_path / "cjk.csv"
    infile.write_text('Name\n"李, 华"\n"李, 明"\n', encoding="utf-8")
    rows = process_name_list(infile, canonicalize_nicknames=True)
    assert len(rows) == 2


def test_slash_in_placeholder_and_annotation_not_split() -> None:
    na_res = clean_name("Smith, N/A")
    assert len(na_res) == 1
    assert (na_res[0].first, na_res[0].last) == ("", "Smith")

    annot_res = clean_name("Jane Smith (D/CA)")
    assert len(annot_res) == 1
    assert (annot_res[0].first, annot_res[0].last) == ("Jane", "Smith")
    assert annot_res[0].annotations == ("D/CA",)


def test_llm_empty_object_falls_back_to_rule_parser() -> None:
    backend = LLMParserBackend(lambda prompts: [{} for _ in prompts])
    res = clean_name("Gus Hall", parser=backend)[0]
    assert res.parser_used == "nameparser"
    assert (res.first, res.last) == ("Gus", "Hall")


def test_csv_with_overlapping_output_column_no_duplicate_headers(
    tmp_path: Path,
) -> None:
    infile = tmp_path / "overlap.csv"
    outfile = tmp_path / "out.csv"
    infile.write_text("Name,FirstName\nJane Smith,ORIGINAL\n", encoding="utf-8")

    process_name_list(infile, outfile=outfile)
    with outfile.open(encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    assert header.count("FirstName") == 1


def test_zero_byte_csv_raises_and_does_not_leave_stale_output_untouched_silently(
    tmp_path: Path,
) -> None:
    infile = tmp_path / "empty.csv"
    outfile = tmp_path / "out.csv"
    infile.write_text("", encoding="utf-8")
    outfile.write_text("old output\n", encoding="utf-8")

    with pytest.raises(KeyError, match="Name"):
        process_name_list(infile, outfile=outfile)


def test_utf8_bom_csv_reads_default_name_column(tmp_path: Path) -> None:
    infile = tmp_path / "bom.csv"
    infile.write_text("\ufeffName\nJane Smith\n", encoding="utf-8")
    rows = process_name_list(infile)
    assert len(rows) == 1
    assert rows[0]["FirstName"] == "JANE"
    assert rows[0]["LastName"] == "Smith"


def test_joint_name_does_not_overwrite_explicit_second_surname() -> None:
    res = clean_name("Smith, John & Jane Doe")
    assert [(r.first, r.last) for r in res] == [("John", "Smith"), ("Jane", "Doe")]


def test_zero_width_space_deleted_not_split() -> None:
    res = clean_name("Jo\u200bhn Smith")
    assert len(res) == 1
    assert (res[0].first, res[0].middle, res[0].last) == ("John", "", "Smith")


def test_repeated_hyphenated_surname_preserved() -> None:
    assert split_hybrid_surname("García-García") == ("GARCIA", "GARCIA")


def test_hypocorism_loader_preserves_hyphenated_canonical_name(tmp_path: Path) -> None:
    nick_file = tmp_path / "nicks.txt"
    nick_file.write_text("Mary-Jane - MJ\n", encoding="utf-8")
    table = load_hypocorism_table(nick_file)
    assert table.canonicals_for("MJ") == ("MARY-JANE",)
    assert table.nicknames_for("Mary-Jane") == ("MJ",)

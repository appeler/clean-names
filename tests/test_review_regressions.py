"""Regression tests for pre-release independent review findings."""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from nom_de_broom import (
    NAME_PARSE_JSON_SCHEMA,
    LLMParserBackend,
    ParsernaamBackend,
    clean_csv,
    clean_name,
    clean_names,
    get_hypocorism_table,
    is_organization,
    iter_clean_csv,
    load_hypocorism_table,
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
    rows = list(iter_clean_csv(infile, canonicalize_nicknames=True))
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

    clean_csv(infile, outfile)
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
        clean_csv(infile, outfile)


def test_utf8_bom_csv_reads_default_name_column(tmp_path: Path) -> None:
    infile = tmp_path / "bom.csv"
    infile.write_text("\ufeffName\nJane Smith\n", encoding="utf-8")
    rows = list(iter_clean_csv(infile))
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
    nick_file.write_text("Mary-Jane - MJ\nMary-Jane -MJ\n", encoding="utf-8")
    table = load_hypocorism_table(nick_file)
    assert table.canonicals_for("MJ") == ("MARY-JANE",)
    assert table.nicknames_for("Mary-Jane") == ("MJ",)


def test_clean_csv_rejects_same_infile_and_outfile(tmp_path: Path) -> None:
    path = tmp_path / "cleaned_names.csv"
    original = "Name\nJane Smith\n"
    path.write_text(original, encoding="utf-8")

    with pytest.raises(ValueError, match="different paths"):
        clean_csv(path, path)
    assert path.read_text(encoding="utf-8") == original


def test_clean_csv_invalid_chunk_size_does_not_truncate_outfile(tmp_path: Path) -> None:
    src = tmp_path / "in.csv"
    dst = tmp_path / "out.csv"
    src.write_text("Name\nJane Smith\n", encoding="utf-8")
    dst.write_text("previous result\n", encoding="utf-8")

    with pytest.raises(ValueError, match="chunk_size"):
        clean_csv(src, dst, chunk_size=0)
    assert dst.read_text(encoding="utf-8") == "previous result\n"


def test_parsernaam_preserves_suffix_and_multitoken_first_label() -> None:
    def fake_first(names: Sequence[str]) -> list[Mapping[str, Any]]:
        return [{"name": n, "type": "first", "prob": 0.99} for n in names]

    res_cjk = clean_name("John 王", parser=ParsernaamBackend(parse_fn=fake_first))[0]
    assert (res_cjk.first, res_cjk.last) == ("John", "王")

    def fake_first_last(names: Sequence[str]) -> list[Mapping[str, Any]]:
        return [{"name": n, "type": "first_last", "prob": 0.98} for n in names]

    res_suf = clean_name(
        "John Smith III", parser=ParsernaamBackend(parse_fn=fake_first_last)
    )[0]
    assert (res_suf.first, res_suf.last, res_suf.roman_numeral) == (
        "John",
        "Smith",
        "III",
    )


def test_multilingual_dedup_only_excludes_cross_language_ambiguous_variants() -> None:
    table = get_hypocorism_table(("en", "es"), dedup_only=True)
    assert table.canonicals_for("Alex") == ()
    assert table.canonicals_for("Fran") == ()
    assert table.canonicalize("Alex") == "ALEX"
    assert table.canonicalize("Bob") == "ROBERT"


def test_iter_clean_csv_hypocorisms_arg_ignored_when_flag_false(tmp_path: Path) -> None:
    infile = tmp_path / "nicks.csv"
    infile.write_text("Name\nBob Smith\nRobert Smith\n", encoding="utf-8")
    rows = list(
        iter_clean_csv(
            infile,
            canonicalize_nicknames=False,
            hypocorisms=get_hypocorism_table(),
        )
    )
    assert len(rows) == 2


def test_dedup_key_preserves_jr_vs_sr_and_short_csv_rows(tmp_path: Path) -> None:
    infile = tmp_path / "gen.csv"
    infile.write_text(
        "Name,Region\nJohn Smith Jr.,East\nJohn Smith Sr.,West\nJohn Smith III\n",
        encoding="utf-8",
    )
    rows = list(iter_clean_csv(infile))
    assert len(rows) == 3
    assert rows[2]["Region"] == ""


def test_joint_annotations_quotes_orgs_and_placeholders() -> None:
    ann = clean_name("Smith, John (deceased) & Jane (incumbent)")
    assert [(r.first, r.last, r.annotations) for r in ann] == [
        ("John", "Smith", ("deceased",)),
        ("Jane", "Smith", ("incumbent",)),
    ]

    bj = clean_name('Robert "B/J" Smith')
    assert len(bj) == 1
    assert (bj[0].first, bj[0].last, bj[0].nickname) == ("Robert", "Smith", "B/J")

    org = clean_name("Smith & Sons LLC")
    assert len(org) == 1
    assert org[0].is_organization is True

    unk = clean_name("Smith, Jane & UNKNOWN")
    assert [(r.first, r.last) for r in unk] == [("Jane", "Smith")]


def test_is_organization_dotted_suffixes_and_union_surname() -> None:
    assert is_organization("Smith L.L.C.") is True
    assert is_organization("ACME P.C.") is True
    assert is_organization("Credit Union of Texas") is True
    assert is_organization("Gabrielle Union") is False


def test_rule_parser_preserves_vi_surname_and_v_middle_initial() -> None:
    vi = clean_name("Nguyen Thi Vi")[0]
    assert (vi.last, vi.roman_numeral) == ("Vi", "")

    mid = clean_name("Jane C. V. Doe")[0]
    assert (mid.first, mid.middle, mid.last, mid.roman_numeral) == (
        "Jane",
        "C. V.",
        "Doe",
        "",
    )


def test_clean_names_deduplicates_llm_prompts_across_annotations() -> None:
    seen_prompts: list[str] = []
    valid = dict.fromkeys(NAME_PARSE_JSON_SCHEMA["required"], "") | {
        "first": "John",
        "last": "Smith",
    }

    def fake_llm(prompts: Sequence[str]) -> list[Mapping[str, Any]]:
        seen_prompts.extend(prompts)
        return [valid for _ in prompts]

    res = clean_names(
        ["Smith,John", "Smith, John", "Smith, John (R)"],
        parser=LLMParserBackend(fake_llm),
    )
    assert seen_prompts == ["Smith, John"]
    assert res[2][0].annotations == ("R",)


def test_llm_last_only_and_strict_schema_and_muse_fallback() -> None:
    called: list[str] = []
    valid = dict.fromkeys(NAME_PARSE_JSON_SCHEMA["required"], "") | {
        "first": "Smith",
        "last": "",
    }

    def fake_llm(prompts: Sequence[str]) -> list[Mapping[str, Any]]:
        called.extend(prompts)
        return [valid for _ in prompts]

    res = clean_name("Smith, (none)", parser=LLMParserBackend(fake_llm))[0]
    assert called == []
    assert (res.first, res.last) == ("", "Smith")

    # Extra unexpected key violates additionalProperties: false -> fallback
    extra = {**valid, "extra": True}
    res_extra = clean_name(
        "Gus Hall", parser=LLMParserBackend(lambda p: [extra for _ in p])
    )[0]
    assert res_extra.parser_used == "nameparser"

    # Muse client raising on one row falls back per row instead of aborting batch
    class FakeMuseClient:
        def complete(self, *_args: Any, **_kwargs: Any) -> Any:
            raise ValueError("ValidationError")

    muse_backend = LLMParserBackend.from_museclient(FakeMuseClient())
    res_muse = clean_name("Gus Hall", parser=muse_backend)[0]
    assert res_muse.parser_used == "nameparser"
    assert (res_muse.first, res_muse.last) == ("Gus", "Hall")


def test_split_hybrid_surname_handles_nonbreaking_hyphen() -> None:
    assert split_hybrid_surname("García\u2011López") == ("GARCIA", "LOPEZ")

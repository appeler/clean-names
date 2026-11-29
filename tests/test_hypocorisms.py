"""Tests for the shared hypocorism (nickname <-> canonical first name) table."""

from __future__ import annotations

from pathlib import Path

from clean_names import (
    DEFAULT_HYPOCORISMS,
    canonical_names,
    canonicalize_first_name,
    get_nicknames,
    load_hypocorism_table,
    process_name_list,
)


def test_default_nicknames_for_canonical() -> None:
    assert get_nicknames("Elizabeth") == ("BETSY", "LIZ")
    assert get_nicknames("Robert") == ("BOB", "BOBBY", "ROB")
    assert get_nicknames("Stephen") == ("STEVE",)
    assert get_nicknames("UnknownName") == ()


def test_default_canonicals_for_nickname() -> None:
    assert canonical_names("Bob") == ("ROBERT",)
    assert canonical_names("Liz") == ("ELIZABETH",)
    assert canonical_names("Al") == ("ALBERT", "ALFRED")
    assert canonical_names("Pat") == ("PATRICIA", "PATRICK")


def test_canonicalize_only_unambiguous_nicknames() -> None:
    assert canonicalize_first_name("Bob") == "ROBERT"
    assert canonicalize_first_name("bobby") == "ROBERT"
    assert canonicalize_first_name("Liz") == "ELIZABETH"
    # Ambiguous nicknames are preserved, not silently collapsed
    assert canonicalize_first_name("Al") == "AL"
    assert canonicalize_first_name("Pat") == "PAT"
    assert canonicalize_first_name("   ") == ""


def test_load_hypocorism_table_parses_search_names_format(tmp_path: Path) -> None:
    nick_file = tmp_path / "nick_names.txt"
    nick_file.write_text(
        "# comment\n"
        "Robert -Bob, Bobby\n"
        "Steven, Stephen\t- Steve\n"
        "Alfred - Al\n"
        "Albert - Al\n",
        encoding="utf-8",
    )
    table = load_hypocorism_table(nick_file)
    assert table.nicknames_for("Robert") == ("BOB", "BOBBY")
    assert table.canonicals_for("Steve") == ("STEPHEN", "STEVEN")
    assert table.canonicalize("Bob") == "ROBERT"
    assert table.canonicalize("Al") == "AL"


def test_process_name_list_canonicalize_nicknames_dedup(tmp_path: Path) -> None:
    infile = tmp_path / "nicks.csv"
    infile.write_text(
        "Name\nRobert Smith\nBob Smith\nAl Jones\nAlbert Jones\nAlfred Jones\n",
        encoding="utf-8",
    )

    without = process_name_list(infile, canonicalize_nicknames=False)
    assert len(without) == 5

    with_canon = process_name_list(infile, canonicalize_nicknames=True)
    # Bob Smith collapses into Robert Smith, while Al/Albert/Alfred stay distinct
    assert len(with_canon) == 4
    assert DEFAULT_HYPOCORISMS.canonicalize("Bob") == "ROBERT"

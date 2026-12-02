"""Tests for the shared English + Spanish hypocorism tables."""

from __future__ import annotations

from pathlib import Path

import pytest

from nom_de_broom import (
    canonical_names,
    canonicalize_first_name,
    get_hypocorism_table,
    get_nicknames,
    iter_clean_csv,
    load_hypocorism_table,
)


def test_default_nicknames_for_english_and_spanish_canonicals() -> None:
    assert get_nicknames("Elizabeth") == (
        "BETH",
        "BETSY",
        "BETTY",
        "ELIZA",
        "LIZ",
        "LIZZIE",
    )
    assert get_nicknames("Robert") == ("BOB", "BOBBY", "ROB", "ROBBIE", "ROBBY")
    assert get_nicknames("Stephen") == ("STEVE", "STEVIE")
    assert get_nicknames("Francisco") == ("CURRO", "FRAN", "KIKO", "PACO", "PANCHO")
    assert get_nicknames("José") == ("CHEO", "CHEPE", "PEPE")
    assert get_nicknames("Guadalupe") == ("LUPE", "LUPITA")
    assert get_nicknames("UnknownName") == ()


def test_default_canonicals_for_nickname() -> None:
    assert canonical_names("Bob") == ("ROBERT",)
    assert canonical_names("Bill") == ("WILLIAM",)
    assert canonical_names("Liz") == ("ELIZABETH",)
    assert canonical_names("Al") == ("ALBERT", "ALEXANDER", "ALFRED")
    assert canonical_names("Pat") == ("PATRICIA", "PATRICK")
    assert canonical_names("Pepe") == ("JOSE",)
    assert canonical_names("Paco") == ("FRANCISCO",)
    assert canonical_names("Chuy") == ("JESUS",)
    assert canonical_names("Nacho") == ("IGNACIO",)
    assert canonical_names("Lalo") == ("EDUARDO",)
    assert canonical_names("Memo") == ("GUILLERMO",)
    assert canonical_names("Beto") == ("ALBERTO", "HUMBERTO", "NORBERTO", "ROBERTO")
    assert canonical_names("Toni") == ("ANTONIA", "ANTONIO")


def test_canonicalize_only_unambiguous_nicknames() -> None:
    assert canonicalize_first_name("Bob") == "ROBERT"
    assert canonicalize_first_name("bobby") == "ROBERT"
    assert canonicalize_first_name("Bill") == "WILLIAM"
    assert canonicalize_first_name("Pepe") == "JOSE"
    assert canonicalize_first_name("Pancho") == "FRANCISCO"
    assert canonicalize_first_name("Toño") == "ANTONIO"
    # Ambiguous nicknames are preserved, not silently collapsed
    assert canonicalize_first_name("Al") == "AL"
    assert canonicalize_first_name("Pat") == "PAT"
    assert canonicalize_first_name("Beto") == "BETO"
    assert canonicalize_first_name("Toni") == "TONI"
    assert canonicalize_first_name("Cris") == "CRIS"
    assert canonicalize_first_name("   ") == ""


def test_language_scoped_tables() -> None:
    en_only = get_hypocorism_table(("en",))
    es_only = get_hypocorism_table(("es",))

    assert en_only.canonicalize("Pepe") == "PEPE"
    assert es_only.canonicalize("Pepe") == "JOSE"
    assert es_only.canonicalize("Bob") == "BOB"
    assert en_only.canonicalize("Bob") == "ROBERT"
    assert es_only.canonicalize("Lupe") == "GUADALUPE"

    with pytest.raises(ValueError, match="Unsupported hypocorism language"):
        get_hypocorism_table(("xx",))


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


def test_iter_clean_csv_canonicalize_nicknames_dedup(tmp_path: Path) -> None:
    infile = tmp_path / "nicks.csv"
    infile.write_text(
        "Name\nRobert Smith\nBob Smith\nJosé García\nPepe García\n"
        "Al Jones\nAlbert Jones\nAlfred Jones\n",
        encoding="utf-8",
    )

    without = list(iter_clean_csv(infile, canonicalize_nicknames=False))
    assert len(without) == 7

    with_canon = list(iter_clean_csv(infile, canonicalize_nicknames=True))
    # Bob -> Robert and Pepe -> José collapse; Al/Albert/Alfred stay distinct
    assert len(with_canon) == 5
    table = get_hypocorism_table()
    assert table.canonicalize("Bob") == "ROBERT"
    with pytest.raises(TypeError):
        table.canonical_to_nicknames["BOB"] = ()  # type: ignore[index]

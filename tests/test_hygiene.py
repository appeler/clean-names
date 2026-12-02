"""Tests for pre-parse hygiene, Census normalization, and hybrid surname splitting."""

from __future__ import annotations

import pytest

from nom_de_broom import (
    census_normalize,
    clean_name,
    fold_to_ascii,
    is_organization,
    is_placeholder,
    normalize_raw_name,
    normalize_unicode,
    split_hybrid_surname,
)


def test_normalize_unicode_and_curly_punctuation() -> None:
    raw = "\ufeff  O\u2019Brien\u2013Smith\u200b  \u201cBob\u201d "
    assert normalize_unicode(raw) == 'O\'Brien-Smith "Bob"'


def test_fold_to_ascii() -> None:
    assert fold_to_ascii("García-López") == "Garcia-Lopez"
    assert fold_to_ascii("Núñez") == "Nunez"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", True),
        ("   ", True),
        ("N/A", True),
        ("unknown", True),
        ("REDACTED", True),
        ("12345", True),
        ("---", True),
        ("Gus Hall", False),
        ("K", False),
    ],
)
def test_is_placeholder(raw: str, expected: bool) -> None:
    assert is_placeholder(raw) is expected


def test_apostrophes_preserved_not_treated_as_quotes() -> None:
    res = normalize_raw_name("O'Brien, D'Angelo")
    assert len(res) == 1
    assert res[0].cleaned == "O'Brien, D'Angelo"
    assert res[0].nicknames == ()


def test_stray_space_after_apostrophe_fixed() -> None:
    res = normalize_raw_name("D' Oyen, John")
    assert len(res) == 1
    assert res[0].cleaned == "D'Oyen, John"


def test_extracts_quoted_nickname_and_parenthetical_annotations() -> None:
    res = normalize_raw_name('Smith, John "Johnny" (D-CA) [Incumbent]')
    assert len(res) == 1
    assert res[0].cleaned == "Smith, John"
    assert res[0].nicknames == ("Johnny",)
    assert res[0].annotations == ("D-CA", "Incumbent")

    cleaned = clean_name('Smith, John "Johnny" (D-CA)')
    assert len(cleaned) == 1
    assert cleaned[0].nickname == "Johnny"
    assert cleaned[0].annotations == ("D-CA",)
    assert cleaned[0].first == "John"
    assert cleaned[0].last == "Smith"


def test_single_quoted_nickname_extracted_with_apostrophe_surname() -> None:
    res = normalize_raw_name("O'Connor, Patrick 'Pat'")
    assert len(res) == 1
    assert res[0].cleaned == "O'Connor, Patrick"
    assert res[0].nicknames == ("Pat",)


def test_joint_name_propagates_shared_surname() -> None:
    res = normalize_raw_name("Smith, John & Jane")
    assert [r.cleaned for r in res] == ["Smith, John", "Smith, Jane"]

    cleaned = clean_name("Smith, John & Jane")
    assert [(c.first, c.last) for c in cleaned] == [
        ("John", "Smith"),
        ("Jane", "Smith"),
    ]


def test_split_joint_can_be_disabled() -> None:
    res = normalize_raw_name("Jane Doe & John Smith", split_joint=False)
    assert len(res) == 1
    assert res[0].cleaned == "Jane Doe & John Smith"


def test_comma_missing_space_is_fixed() -> None:
    res = normalize_raw_name("SMITH,JOHN")
    assert len(res) == 1
    assert res[0].cleaned == "SMITH, JOHN"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("De La Cruz", "DELACRUZ"),
        ("García-López", "GARCIALOPEZ"),
        ("O'Brien", "OBRIEN"),
        ("Smith-Jones", "SMITHJONES"),
        ("Van Der Meer", "VANDERMEER"),
    ],
)
def test_census_normalize(raw: str, expected: str) -> None:
    assert census_normalize(raw) == expected


@pytest.mark.parametrize(
    ("surname", "expected"),
    [
        ("Smith", ("SMITH",)),
        ("Kennedy-Wall", ("KENNEDY", "WALL")),
        ("García-López", ("GARCIA", "LOPEZ")),
        ("Caraballo Santiago", ("CARABALLO", "SANTIAGO")),
        ("De La Cruz", ("DELACRUZ",)),
        ("Van Der Meer", ("VANDERMEER",)),
        ("Mc Adams", ("MCADAMS",)),
        ("ST JACQUES", ("STJACQUES",)),
        ("Torres O'Connor", ("TORRES", "OCONNOR")),
        ("D' Oyen", ("DOYEN",)),
        ("DE MELLO E SILVA", ("DEMELLO", "SILVA")),
        ("Ortega y Gasset", ("ORTEGA", "GASSET")),
        ("De La Cruz-García", ("DELACRUZ", "GARCIA")),
        ("", ()),
    ],
)
def test_split_hybrid_surname(surname: str, expected: tuple[str, ...]) -> None:
    assert split_hybrid_surname(surname) == expected


def test_clean_name_populates_census_last_and_surname_parts() -> None:
    cleaned = clean_name("García-López, María")
    assert len(cleaned) == 1
    assert cleaned[0].census_last == "GARCIALOPEZ"
    assert cleaned[0].surname_parts == ("GARCIA", "LOPEZ")


def test_clean_name_skips_placeholders() -> None:
    assert clean_name("N/A") == []
    assert clean_name("UNKNOWN") == []
    assert clean_name("(none)") == []


def test_clean_name_last_only_when_given_is_placeholder() -> None:
    cleaned = clean_name("Sebastian, (none)")
    assert len(cleaned) == 1
    assert cleaned[0].first == ""
    assert cleaned[0].last == "Sebastian"
    assert cleaned[0].census_last == "SEBASTIAN"
    assert cleaned[0].annotations == ("none",)


def test_clean_name_preserves_title_like_surnames_before_comma() -> None:
    goodman = clean_name("GOODMAN SMITH, JANE")[0]
    assert goodman.first == "JANE"
    assert goodman.last == "GOODMAN SMITH"
    assert goodman.title == ""
    assert goodman.surname_parts == ("GOODMAN", "SMITH")

    pastor = clean_name("Pastor Parejo, Alfredo")[0]
    assert pastor.first == "Alfredo"
    assert pastor.last == "Pastor Parejo"
    assert pastor.title == ""
    assert pastor.surname_parts == ("PASTOR", "PAREJO")

    doctor = clean_name("Dr. Smith, John")[0]
    assert doctor.first == "John"
    assert doctor.last == "Smith"
    assert doctor.title == "Dr."


def test_bracketed_placeholders_and_org_detection() -> None:
    assert is_placeholder("<UNKNOWN>") is True
    assert is_placeholder("***") is True
    assert is_placeholder("DO NOT USE") is True
    assert clean_name("<UNKNOWN>") == []

    assert is_organization("ACME HOLDINGS LLC") is True
    assert is_organization("FRIENDS OF JANE DOE") is True
    assert is_organization("SMITH FOR CONGRESS") is True
    assert is_organization("ESTATE OF JOHN DOE") is True
    assert is_organization("Jane Smith") is False

    org = clean_name("ACME HOLDINGS LLC")[0]
    assert org.is_organization is True
    person = clean_name("Jane Smith")[0]
    assert person.is_organization is False


def test_joint_name_with_middle_initials_and_couple_honorifics() -> None:
    couple = clean_name("Smith, John A. & Jane B.")
    assert [(c.first, c.middle, c.last) for c in couple] == [
        ("John", "A.", "Smith"),
        ("Jane", "B.", "Smith"),
    ]

    mr_mrs = clean_name("Mr. & Mrs. John Smith")
    assert len(mr_mrs) == 1
    assert mr_mrs[0].last == "Smith"
    assert mr_mrs[0].first == "John"


def test_non_honorific_title_like_first_names_without_adhoc_list() -> None:
    baron = clean_name("Baron Trump")[0]
    assert (baron.first, baron.last, baron.title) == ("Baron", "Trump", "")

    pope = clean_name("Pope Smith")[0]
    assert (pope.first, pope.last, pope.title) == ("Pope", "Smith", "")

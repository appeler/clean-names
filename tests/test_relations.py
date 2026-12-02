"""Relationship labels in electoral records should yield one row per candidate."""

import csv
from pathlib import Path

import pytest

from nom_de_broom import clean_csv, clean_name, clean_names, normalize_raw_name


@pytest.mark.parametrize("split_joint", [True, False])
@pytest.mark.parametrize(
    ("raw", "name", "relation", "relative"),
    [
        ("Kanhiya Lal S/o Goutam Lal", "Kanhiya Lal", "son of", "Goutam Lal"),
        ("A.K.S/O RAMSAJEEWAN", "A.K.", "son of", "RAMSAJEEWAN"),
        ("JANKI /W/O BHARTHA", "JANKI", "wife of", "BHARTHA"),
        ("Prathapan(s/o Ayyappan)", "Prathapan", "son of", "Ayyappan"),
        ("Rani [D/0: Shyam] Devi", "Rani Devi", "daughter of", "Shyam"),
        ("पूसी देवी पत्नी सेवाराम", "पूसी देवी", "wife of", "सेवाराम"),
        ("Rani Daughter of Late Shyam", "Rani", "daughter of", "Late Shyam"),
    ],
)
def test_labeled_relative(raw, name, relation, relative, split_joint):
    (item,) = normalize_raw_name(raw, split_joint=split_joint)
    assert (item.cleaned, item.relation, item.relative) == (name, relation, relative)
    (person,) = clean_name(raw, split_joint=split_joint)
    assert (person.relation, person.relative) == (relation, relative)


def test_joint_people_with_relatives_and_notes():
    people = clean_name("Manoj S/O Swai & Rani (D/O Shyam) [Ward 2]")
    assert [(p.first, p.relative) for p in people] == [
        ("Manoj", "Swai"),
        ("Rani", "Shyam"),
    ]
    assert people[1].annotations == ("Ward 2",)
    assert len(clean_name("Jane Doe/John Smith")) == 2
    assert clean_name("C. O. Paul")[0].relation == ""
    assert clean_name("Rama C/O Shyam")[0].is_organization


@pytest.mark.parametrize("chunk_size", [1, 10])
def test_relatives_survive_batch_and_csv_dedup(tmp_path: Path, chunk_size):
    names = [
        "Manoj Kumar S/o Swai Singh",
        "Manoj Kumar S/o Keshar Dev",
        "MANOJ KUMAR son of SWAI SINGH",
        "Manoj Kumar",
    ]
    batch = clean_names(names)
    assert [p.relative for (p,) in batch] == [
        "Swai Singh",
        "Keshar Dev",
        "SWAI SINGH",
        "",
    ]
    infile, outfile = tmp_path / "names.csv", tmp_path / "out.csv"
    infile.write_text("Name\n" + "\n".join(names), encoding="utf-8")
    assert (
        clean_csv(infile, outfile, chunk_size=chunk_size, canonicalize_nicknames=True)
        == 3
    )
    with outfile.open() as f:
        records = list(csv.DictReader(f))
    assert [(r["Relation"], r["Relative"]) for r in records] == [
        ("son of", "Swai Singh"),
        ("son of", "Keshar Dev"),
        ("", ""),
    ]
    assert [r["Name"] for r in records] == [names[0], names[1], names[3]]


def test_source_relative_column_survives(tmp_path):
    infile, outfile = tmp_path / "input.csv", tmp_path / "output.csv"
    infile.write_text("Name,Relative\nManoj Kumar S/o Swai Singh,original value\n")
    clean_csv(infile, outfile)
    with outfile.open() as f:
        (record,) = csv.DictReader(f)
    assert record["Relative"] == "original value"
    assert record["ParsedRelative"] == "Swai Singh"


def test_relative_keeps_its_own_nickname_and_notes():
    for name in (
        'Manoj "Sonny" Kumar S/o Ram "Babu" Singh',
        'Manoj "Sonny" Kumar (S/o Ram "Babu" Singh)',
    ):
        (person,) = clean_name(name)
        assert person.nickname == "Sonny"
        assert person.relative == 'Ram "Babu" Singh'
    for quoted in ('"Babu" Singh', "'Babu' Singh"):
        (person,) = clean_name(f"Manoj S/O {quoted}")
        assert (person.first, person.nickname, person.relative) == ("Manoj", "", quoted)
    (person,) = clean_name("Manoj S/o Ram [Babu] Singh")
    assert person.relative == "Ram [Babu] Singh"
    assert person.annotations == ()
    (person,) = clean_name('Manoj "son of Delhi" Kumar')
    assert person.relative == ""
    assert person.nickname == "son of Delhi"

"""Tests for the Kaikki + empirical-frequency hypocorism pipeline and CSV loader."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from nom_de_broom import load_hypocorisms_csv

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_pipeline_module():
    script_path = REPO_ROOT / "scripts" / "build_hypocorisms.py"
    spec = importlib.util.spec_from_file_location("build_hypocorisms", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["build_hypocorisms"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_kaikki_pipeline_extraction_tiering_and_csv_loader(tmp_path: Path) -> None:
    mod = _load_pipeline_module()

    es_jsonl = tmp_path / "es.jsonl"
    es_records = [
        {
            "word": "Pepe",
            "senses": [
                {
                    "glosses": ["a diminutive of the male given name José"],
                    "tags": ["masculine"],
                    "categories": [{"name": "Spanish diminutives of male given names"}],
                }
            ],
        },
        {
            "word": "Paco",
            "senses": [
                {
                    "glosses": ["a diminutive of the male given name Francisco"],
                    "tags": ["masculine"],
                    "categories": [{"name": "Spanish diminutives of male given names"}],
                }
            ],
        },
        {
            "word": "Paquito",
            "senses": [
                {
                    "glosses": ["a diminutive of the male given name Paco"],
                    "tags": ["masculine", "endearing"],
                    "categories": [{"name": "Spanish diminutives of male given names"}],
                }
            ],
        },
        {
            "word": "Luismi",
            "senses": [
                {
                    "glosses": ["a diminutive of the male given name Luis Miguel"],
                    "tags": ["masculine"],
                    "categories": [{"name": "Spanish diminutives of male given names"}],
                }
            ],
        },
        {
            "word": "Beto",
            "senses": [
                {
                    "glosses": [
                        "a diminutive of the male given names Roberto and Alberto"
                    ],
                    "tags": ["masculine"],
                    "categories": [{"name": "Spanish diminutives of male given names"}],
                }
            ],
        },
    ]
    es_jsonl.write_text(
        "\n".join(json.dumps(r) for r in es_records) + "\n", encoding="utf-8"
    )

    en_jsonl = tmp_path / "en.jsonl"
    en_records = [
        {
            "word": "Bill",
            "senses": [
                {
                    "glosses": ["a diminutive of the male given name William"],
                    "tags": ["masculine"],
                    "categories": [{"name": "English diminutives of male given names"}],
                },
                {
                    "glosses": ["a diminutive of the male given name Bilal"],
                    "tags": ["masculine", "rare"],
                    "categories": [{"name": "English diminutives of male given names"}],
                },
            ],
        },
        {
            "word": "Wilcock",
            "senses": [
                {
                    "glosses": ["a diminutive of the male given name William"],
                    "tags": ["masculine", "archaic"],
                    "categories": [{"name": "English diminutives of male given names"}],
                }
            ],
        },
    ]
    en_jsonl.write_text(
        "\n".join(json.dumps(r) for r in en_records) + "\n", encoding="utf-8"
    )

    freq_csv = tmp_path / "freq.csv"
    freq_csv.write_text(
        "name,first_count\n"
        "JOSE,10000\n"
        "PEPE,5\n"
        "FRANCISCO,8000\n"
        "PACO,10\n"
        "PAQUITO,5\n"
        "ROBERTO,5000\n"
        "ALBERTO,4000\n"
        "BETO,5\n"
        "WILLIAM,200000\n"
        "BILL,1500\n"
        "BILAL,200\n",
        encoding="utf-8",
    )

    out_csv = tmp_path / "hypocorisms.csv"
    exit_code = mod.main(
        [
            "--kaikki",
            f"es={es_jsonl}",
            "--kaikki",
            f"en={en_jsonl}",
            "--freq",
            str(freq_csv),
            "--snapshot",
            "2026-10-31",
            "-o",
            str(out_csv),
        ]
    )
    assert exit_code == 0

    # Modern dedup_only: Pepe -> JOSE, Paco/Paquito -> FRANCISCO, Bill -> WILLIAM
    dedup_table = load_hypocorisms_csv(out_csv, dedup_only=True, include_archaic=False)
    assert dedup_table.canonicalize("Pepe") == "JOSE"
    assert dedup_table.canonicalize("Paquito") == "FRANCISCO"
    assert dedup_table.canonicalize("Bill") == "WILLIAM"
    # Beto (ambiguous), Luismi (multi-word), Wilcock (archaic) excluded
    assert dedup_table.canonicalize("Beto") == "BETO"
    assert dedup_table.canonicalize("Wilcock") == "WILCOCK"

    # Historical dedup_only: Wilcock IS both is_archaic=true AND dedup_safe=true!
    hist_dedup = load_hypocorisms_csv(out_csv, dedup_only=True, include_archaic=True)
    assert hist_dedup.canonicalize("Wilcock") == "WILLIAM"

    # Modern search expansion (default): includes Beto & Luismi, excludes Wilcock
    search_table = load_hypocorisms_csv(out_csv)
    assert search_table.canonicals_for("Beto") == ("ALBERTO", "ROBERTO")
    assert search_table.canonicals_for("Luismi") == ("LUIS MIGUEL",)
    assert search_table.canonicals_for("Wilcock") == ()

    # Language filtering
    es_only = load_hypocorisms_csv(out_csv, languages=("es",))
    assert es_only.canonicalize("Pepe") == "JOSE"
    assert es_only.canonicalize("Bill") == "BILL"


def test_gender_frequency_gate_blocks_cross_gender_dedup_trap(tmp_path: Path) -> None:
    mod = _load_pipeline_module()
    en_jsonl = tmp_path / "en.jsonl"
    en_jsonl.write_text(
        json.dumps(
            {
                "word": "Sonny",
                "senses": [
                    {
                        "glosses": ["a diminutive of the female given name Sonia"],
                        "tags": ["feminine"],
                        "categories": [
                            {"name": "English diminutives of female given names"}
                        ],
                    }
                ],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    freq_csv = tmp_path / "freq.csv"
    freq_csv.write_text("name,first_count\nSONIA,10000\nSONNY,500\n", encoding="utf-8")
    gender_csv = tmp_path / "ssa.csv"
    gender_csv.write_text(
        "name,sex,count\nSONNY,M,480\nSONNY,F,20\nSONIA,F,10000\n", encoding="utf-8"
    )
    out_csv = tmp_path / "out.csv"

    mod.main(
        [
            "--kaikki",
            f"en={en_jsonl}",
            "--freq",
            str(freq_csv),
            "--gender-freq",
            str(gender_csv),
            "-o",
            str(out_csv),
        ]
    )
    dedup_table = load_hypocorisms_csv(out_csv, dedup_only=True)
    # Sonny (96% M) must NOT be dedup_safe for Sonia (F)
    assert dedup_table.canonicalize("Sonny") == "SONNY"


def test_builder_cyrillic_bad_freq_header_and_order_independent_archaic(
    tmp_path: Path,
) -> None:
    mod = _load_pipeline_module()

    # Cyrillic Russian diminutive preserved rather than emptied by ASCII folding
    ru_jsonl = tmp_path / "ru.jsonl"
    ru_jsonl.write_text(
        json.dumps(
            {
                "word": "Саша",
                "senses": [
                    {
                        "glosses": ["a diminutive of the male given name Александр"],
                        "tags": ["masculine"],
                        "categories": [
                            {"name": "Russian diminutives of male given names"}
                        ],
                    }
                ],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    ru_edges = mod.extract_kaikki_edges(ru_jsonl, "ru")
    assert len(ru_edges) == 1
    assert (ru_edges[0].canonical, ru_edges[0].variant) == ("Александр", "Саша")

    # Missing count column raises ValueError instead of silently returning {}
    bad_freq = tmp_path / "bad_freq.csv"
    bad_freq.write_text("name,frequency\nALEX,900\n", encoding="utf-8")
    with pytest.raises(ValueError, match="first_count"):
        mod.load_frequency_table(bad_freq)

    # Archaic sense appearing before current sense stays non-archaic
    en_jsonl = tmp_path / "order.jsonl"
    en_jsonl.write_text(
        json.dumps(
            {
                "word": "Rob",
                "senses": [
                    {
                        "glosses": ["a diminutive of the male given name Robert"],
                        "tags": ["masculine", "archaic"],
                        "categories": [
                            {"name": "English diminutives of male given names"}
                        ],
                    },
                    {
                        "glosses": ["a diminutive of the male given name Robert"],
                        "tags": ["masculine"],
                        "categories": [
                            {"name": "English diminutives of male given names"}
                        ],
                    },
                ],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    edges = mod.extract_kaikki_edges(en_jsonl, "en")
    assert len(edges) == 1
    assert "archaic" not in edges[0].tags

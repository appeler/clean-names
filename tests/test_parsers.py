"""Tests for pluggable parser backends (rule, ML, LLM, cascade)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from nom_de_broom import (
    NAME_PARSE_JSON_SCHEMA,
    NAME_PARSE_SYSTEM_PROMPT,
    CascadeBackend,
    LLMParserBackend,
    NameparserBackend,
    ParsernaamBackend,
    clean_name,
    clean_names,
    is_ambiguous,
    normalize_raw_name,
    resolve_parser,
)


def test_resolve_parser_errors_on_unknown_name() -> None:
    assert isinstance(resolve_parser("nameparser"), NameparserBackend)
    assert isinstance(resolve_parser("parsernaam"), ParsernaamBackend)
    with pytest.raises(ValueError, match="Unknown parser"):
        resolve_parser("nonexistent")


def test_parsernaam_backend_uses_high_confidence_and_falls_back() -> None:
    def fake_model(names: Sequence[str]) -> list[Mapping[str, Any]]:
        mapping: dict[str, dict[str, Any]] = {
            "Kim Yeon": {"type": "last_first", "score": 0.95},
            "Nicholas Turner": {"type": "first_last", "score": 0.92},
            "Ambiguous Name": {"type": "last_first", "score": 0.40},
            "Unknown Token": {"type": "unknown", "score": 0.0},
        }
        return [mapping[n] for n in names]

    backend = ParsernaamBackend(ml_threshold=0.8, parse_fn=fake_model)
    grouped = clean_names(
        ["Kim Yeon", "Nicholas Turner", "Ambiguous Name", "Unknown Token"],
        parser=backend,
    )

    kim = grouped[0][0]
    assert (kim.first, kim.last) == ("Yeon", "Kim")
    assert kim.parser_used == "parsernaam"
    assert kim.model_score == pytest.approx(0.95)

    nicholas = grouped[1][0]
    assert (nicholas.first, nicholas.last) == ("Nicholas", "Turner")
    assert nicholas.parser_used == "parsernaam"

    # Below threshold falls back to deterministic nameparser with model_score=None
    ambig = grouped[2][0]
    assert (ambig.first, ambig.last) == ("Ambiguous", "Name")
    assert ambig.parser_used == "nameparser"
    assert ambig.model_score is None

    unk = grouped[3][0]
    assert unk.parser_used == "nameparser"
    assert unk.model_score is None


def test_parsernaam_backend_invalid_threshold() -> None:
    with pytest.raises(ValueError, match="ml_threshold"):
        ParsernaamBackend(ml_threshold=1.5)


def test_llm_backend_parses_dict_and_json_and_falls_back_on_error() -> None:
    def fake_llm(prompts: Sequence[str]) -> list[Mapping[str, Any] | str | None]:
        return [
            {
                "title": "",
                "first": "Angelica",
                "middle": "",
                "last": "Caraballo Santiago",
                "suffix": "",
                "roman_numeral": "",
                "nickname": "",
            },
            "```json\n"
            + json.dumps(
                {
                    "title": "",
                    "first": "VICTOR",
                    "middle": "",
                    "last": "ORTEGA JIMENEZ",
                    "suffix": "",
                    "roman_numeral": "",
                    "nickname": "",
                }
            )
            + "\n```",
            None,
            "not valid json",
        ]

    backend = LLMParserBackend(fake_llm, parser_name="llm:test")
    grouped = clean_names(
        [
            "Angelica Caraballo Santiago",
            "VICTOR ORTEGA JIMENEZ",
            "HALL, GUS",
            "UDALL, MORRIS K.",
        ],
        parser=backend,
    )

    angelica = grouped[0][0]
    assert angelica.first == "Angelica"
    assert angelica.middle == ""
    assert angelica.last == "Caraballo Santiago"
    assert angelica.census_last == "CARABALLOSANTIAGO"
    assert angelica.surname_parts == ("CARABALLO", "SANTIAGO")
    assert angelica.parser_used == "llm:test"

    victor = grouped[1][0]
    assert victor.last == "ORTEGA JIMENEZ"
    assert victor.surname_parts == ("ORTEGA", "JIMENEZ")

    # Failed/malformed rows fall back cleanly to nameparser
    assert grouped[2][0].parser_used == "nameparser"
    assert grouped[2][0].last == "HALL"
    assert grouped[3][0].parser_used == "nameparser"
    assert grouped[3][0].last == "UDALL"


def test_llm_backend_from_museclient_passes_schema_and_prompt() -> None:
    calls: list[dict[str, Any]] = []

    class FakeMuseClient:
        def complete(
            self,
            messages: list[dict[str, str]],
            *,
            schema: dict[str, Any],
            max_completion_tokens: int,
            reasoning_effort: str,
        ) -> dict[str, str]:
            calls.append(
                {
                    "messages": messages,
                    "schema": schema,
                    "max_completion_tokens": max_completion_tokens,
                    "reasoning_effort": reasoning_effort,
                }
            )
            return {
                "title": "",
                "first": "Angelica",
                "middle": "",
                "last": "Caraballo Santiago",
                "suffix": "",
                "roman_numeral": "",
                "nickname": "",
            }

    backend = LLMParserBackend.from_museclient(FakeMuseClient())
    res = clean_name("Angelica Caraballo Santiago", parser=backend)
    assert len(res) == 1
    assert res[0].last == "Caraballo Santiago"
    assert res[0].parser_used == "llm:museclient"
    assert len(calls) == 1
    assert calls[0]["schema"] is NAME_PARSE_JSON_SCHEMA
    assert calls[0]["messages"][0]["content"] == NAME_PARSE_SYSTEM_PROMPT


def test_is_ambiguous_and_cascade_escalates_only_hard_rows() -> None:
    seen_by_escalator: list[str] = []

    def fake_escalator(prompts: Sequence[str]) -> list[Mapping[str, Any]]:
        seen_by_escalator.extend(prompts)
        return [
            {
                "title": "",
                "first": "Angelica",
                "middle": "",
                "last": "Caraballo Santiago",
                "suffix": "",
                "roman_numeral": "",
                "nickname": "",
            }
            for _ in prompts
        ]

    cascade = CascadeBackend(
        escalator=LLMParserBackend(fake_escalator, parser_name="llm:test")
    )

    inputs = [
        "HALL, GUS",  # comma-formatted -> NOT escalated
        "Stephen Carter",  # 2-token standard -> NOT escalated
        "John Q. Smith",  # single-letter middle initial -> NOT escalated
        "Angelica Caraballo Santiago",  # uncomma'd 3-word -> ESCALATED
    ]
    grouped = clean_names(inputs, parser=cascade)

    assert seen_by_escalator == ["Angelica Caraballo Santiago"]
    assert cascade.last_batch_stats.total == 4
    assert cascade.last_batch_stats.escalated == 1
    assert cascade.last_batch_stats.escalation_rate == pytest.approx(0.25)

    assert grouped[0][0].parser_used == "nameparser"
    assert grouped[1][0].parser_used == "nameparser"
    assert grouped[2][0].parser_used == "nameparser"
    assert grouped[3][0].parser_used == "llm:test"
    assert grouped[3][0].last == "Caraballo Santiago"


def test_is_ambiguous_flags_non_latin_script() -> None:
    hygiene = normalize_raw_name("देव शर्मा")[0]
    parsed = NameparserBackend().parse_one(hygiene)
    assert is_ambiguous(hygiene, parsed) is True


def test_clean_names_deduplicates_identical_inputs_before_calling_llm() -> None:
    seen: list[str] = []

    def fake_llm(prompts: Sequence[str]) -> list[Mapping[str, Any]]:
        seen.extend(prompts)
        return [
            {
                "title": "",
                "first": "Angelica",
                "middle": "",
                "last": "Caraballo Santiago",
                "suffix": "",
                "roman_numeral": "",
                "nickname": "",
            }
            for _ in prompts
        ]

    backend = LLMParserBackend(fake_llm, parser_name="llm:test")
    grouped = clean_names(
        ["Angelica Caraballo Santiago"] * 5,
        parser=backend,
    )
    assert len(grouped) == 5
    assert seen == ["Angelica Caraballo Santiago"]
    assert all(g[0].last == "Caraballo Santiago" for g in grouped)


def test_is_ambiguous_two_token_option_and_org_skip() -> None:
    kim = normalize_raw_name("Kim Yeon")[0]
    parsed_kim = NameparserBackend().parse_one(kim)
    assert is_ambiguous(kim, parsed_kim) is False
    assert is_ambiguous(kim, parsed_kim, escalate_two_token_uncomma=True) is True

    org = normalize_raw_name("ACME HOLDINGS LLC")[0]
    parsed_org = NameparserBackend().parse_one(org)
    assert is_ambiguous(org, parsed_org) is False

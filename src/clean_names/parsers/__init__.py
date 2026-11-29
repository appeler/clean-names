"""Pluggable name parser backends (rule-based, ML, LLM, and cascade)."""

from __future__ import annotations

from clean_names.parsers.base import ParserBackend
from clean_names.parsers.cascade import CascadeBackend, CascadeStats, is_ambiguous
from clean_names.parsers.llm import (
    NAME_PARSE_JSON_SCHEMA,
    NAME_PARSE_SYSTEM_PROMPT,
    LLMParserBackend,
)
from clean_names.parsers.ml import ParsernaamBackend
from clean_names.parsers.rule import NameparserBackend


def resolve_parser(parser: str | ParserBackend = "nameparser") -> ParserBackend:
    """Resolve a parser name or backend instance into a ParserBackend."""
    if isinstance(parser, ParserBackend):
        return parser
    if parser == "nameparser":
        return NameparserBackend()
    if parser == "parsernaam":
        return ParsernaamBackend()
    raise ValueError(
        f"Unknown parser {parser!r}. Expected 'nameparser', 'parsernaam', "
        "or a ParserBackend instance."
    )


__all__ = [
    "NAME_PARSE_JSON_SCHEMA",
    "NAME_PARSE_SYSTEM_PROMPT",
    "CascadeBackend",
    "CascadeStats",
    "LLMParserBackend",
    "NameparserBackend",
    "ParserBackend",
    "ParsernaamBackend",
    "is_ambiguous",
    "resolve_parser",
]

"""Clean, parse, and deduplicate lists of dirty human names."""

from clean_names.core import clean_name, clean_names, process_name_list
from clean_names.hygiene import (
    HygieneResult,
    census_normalize,
    fold_to_ascii,
    is_placeholder,
    normalize_raw_name,
    normalize_unicode,
    split_hybrid_surname,
)
from clean_names.models import CleanedName
from clean_names.parsers import (
    NAME_PARSE_JSON_SCHEMA,
    NAME_PARSE_SYSTEM_PROMPT,
    CascadeBackend,
    CascadeStats,
    LLMParserBackend,
    NameparserBackend,
    ParserBackend,
    ParsernaamBackend,
    is_ambiguous,
    resolve_parser,
)

__version__ = "0.3.0"

__all__ = [
    "NAME_PARSE_JSON_SCHEMA",
    "NAME_PARSE_SYSTEM_PROMPT",
    "CascadeBackend",
    "CascadeStats",
    "CleanedName",
    "HygieneResult",
    "LLMParserBackend",
    "NameparserBackend",
    "ParserBackend",
    "ParsernaamBackend",
    "__version__",
    "census_normalize",
    "clean_name",
    "clean_names",
    "fold_to_ascii",
    "is_ambiguous",
    "is_placeholder",
    "normalize_raw_name",
    "normalize_unicode",
    "process_name_list",
    "resolve_parser",
    "split_hybrid_surname",
]

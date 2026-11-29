"""Clean, parse, and deduplicate lists of dirty human names."""

from importlib.metadata import version

from clean_names.core import (
    clean_name,
    clean_names,
    iter_clean_csv,
    process_name_list,
)
from clean_names.hygiene import (
    HygieneResult,
    census_normalize,
    fold_to_ascii,
    is_organization,
    is_placeholder,
    normalize_raw_name,
    normalize_unicode,
    split_hybrid_surname,
)
from clean_names.hypocorisms import (
    DEFAULT_HYPOCORISMS,
    ENGLISH_HYPOCORISMS,
    SPANISH_HYPOCORISMS,
    HypocorismTable,
    canonical_names,
    canonicalize_first_name,
    get_hypocorism_table,
    get_nicknames,
    load_hypocorism_table,
    load_hypocorisms_csv,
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

__version__ = version("clean-names")

__all__ = [
    "DEFAULT_HYPOCORISMS",
    "ENGLISH_HYPOCORISMS",
    "NAME_PARSE_JSON_SCHEMA",
    "NAME_PARSE_SYSTEM_PROMPT",
    "SPANISH_HYPOCORISMS",
    "CascadeBackend",
    "CascadeStats",
    "CleanedName",
    "HygieneResult",
    "HypocorismTable",
    "LLMParserBackend",
    "NameparserBackend",
    "ParserBackend",
    "ParsernaamBackend",
    "__version__",
    "canonical_names",
    "canonicalize_first_name",
    "census_normalize",
    "clean_name",
    "clean_names",
    "fold_to_ascii",
    "get_hypocorism_table",
    "get_nicknames",
    "is_ambiguous",
    "is_organization",
    "is_placeholder",
    "iter_clean_csv",
    "load_hypocorism_table",
    "load_hypocorisms_csv",
    "normalize_raw_name",
    "normalize_unicode",
    "process_name_list",
    "resolve_parser",
    "split_hybrid_surname",
]

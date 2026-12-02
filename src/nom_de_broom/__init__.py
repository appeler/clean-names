"""Clean, parse, and deduplicate lists of dirty human names."""

from importlib.metadata import version

from nom_de_broom.core import (
    clean_csv,
    clean_name,
    clean_names,
    iter_clean_csv,
)
from nom_de_broom.hygiene import (
    HygieneResult,
    census_normalize,
    fold_to_ascii,
    is_organization,
    is_placeholder,
    normalize_raw_name,
    normalize_unicode,
    split_hybrid_surname,
)
from nom_de_broom.hypocorisms import (
    HypocorismTable,
    canonical_names,
    canonicalize_first_name,
    get_hypocorism_table,
    get_nicknames,
    load_hypocorism_table,
    load_hypocorisms_csv,
)
from nom_de_broom.models import CleanedName
from nom_de_broom.parsers import (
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

__version__ = version("nom-de-broom")

__all__ = [
    "NAME_PARSE_JSON_SCHEMA",
    "NAME_PARSE_SYSTEM_PROMPT",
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
    "clean_csv",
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
    "resolve_parser",
    "split_hybrid_surname",
]

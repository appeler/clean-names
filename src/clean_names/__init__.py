"""Clean, parse, and deduplicate lists of dirty human names."""

from clean_names.core import CleanedName, clean_name, process_name_list
from clean_names.hygiene import (
    HygieneResult,
    census_normalize,
    fold_to_ascii,
    is_placeholder,
    normalize_raw_name,
    normalize_unicode,
    split_hybrid_surname,
)

__version__ = "0.3.0"

__all__ = [
    "CleanedName",
    "HygieneResult",
    "__version__",
    "census_normalize",
    "clean_name",
    "fold_to_ascii",
    "is_placeholder",
    "normalize_raw_name",
    "normalize_unicode",
    "process_name_list",
    "split_hybrid_surname",
]

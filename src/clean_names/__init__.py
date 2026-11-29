"""Clean, parse, and deduplicate lists of dirty human names."""

from clean_names.core import CleanedName, clean_name, process_name_list

__version__ = "0.3.0"

__all__ = [
    "CleanedName",
    "__version__",
    "clean_name",
    "process_name_list",
]

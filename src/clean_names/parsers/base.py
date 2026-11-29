"""Parser backend protocol and shared post-parse normalization helpers."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from clean_names.hygiene import HygieneResult, census_normalize, split_hybrid_surname
from clean_names.models import CleanedName

ROMAN_NUMERALS = frozenset(
    {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
)
_RE_STD_SUFFIX = re.compile(r"\b(JR|SR|PHD)\b(?!\.)", flags=re.IGNORECASE)


def standardize_middle(middle: str) -> str:
    """Append periods to standalone single-letter middle initials."""
    tokens = []
    for token in middle.split():
        if len(token) == 1 and token.isalpha():
            tokens.append(f"{token}.")
        else:
            tokens.append(token)
    return " ".join(tokens)


def standardize_suffix(suffix: str) -> str:
    """Ensure JR/SR/PHD suffixes have trailing periods."""
    if not suffix:
        return ""
    return _RE_STD_SUFFIX.sub(r"\1.", suffix).strip()


def build_cleaned_name(
    *,
    first: str,
    middle: str,
    last: str,
    hygiene: HygieneResult,
    roman_numeral: str = "",
    title: str = "",
    suffix: str = "",
    nickname: str = "",
    parser_used: str = "nameparser",
    model_score: float | None = None,
) -> CleanedName:
    """Construct a normalized CleanedName with consistent post-parse fields."""
    norm_middle = standardize_middle(middle.strip())
    norm_suffix = standardize_suffix(suffix.strip())
    norm_last = last.strip()
    norm_nick = ", ".join(hygiene.nicknames) if hygiene.nicknames else nickname.strip()
    return CleanedName(
        first=first.strip(),
        middle=norm_middle,
        last=norm_last,
        roman_numeral=roman_numeral.strip().upper(),
        title=title.strip(),
        suffix=norm_suffix,
        nickname=norm_nick,
        annotations=hygiene.annotations,
        census_last=census_normalize(norm_last),
        surname_parts=split_hybrid_surname(norm_last),
        parser_used=parser_used,
        model_score=model_score,
    )


@runtime_checkable
class ParserBackend(Protocol):
    """Protocol implemented by all name parser backends."""

    name: str

    def parse_one(self, hygiene: HygieneResult) -> CleanedName:
        """Parse a single HygieneResult into a CleanedName."""
        ...

    def parse_batch(self, items: Sequence[HygieneResult]) -> list[CleanedName]:
        """Parse a sequence of HygieneResult objects in input order."""
        ...

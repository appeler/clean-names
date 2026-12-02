"""Parser backend protocol and shared post-parse normalization helpers."""

import re
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from nom_de_broom.hygiene import HygieneResult, census_normalize, split_hybrid_surname
from nom_de_broom.models import CleanedName

ROMAN_NUMERALS = frozenset(
    {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
)
DEFAULT_DOTTED_SUFFIXES: tuple[str, ...] = ("JR", "SR", "PHD", "ESQ")
_RE_DEFAULT_DOTTED_SUFFIX = re.compile(
    r"\b(" + "|".join(DEFAULT_DOTTED_SUFFIXES) + r")\b(?!\.)",
    flags=re.IGNORECASE,
)


def standardize_middle(middle: str) -> str:
    """Append periods to standalone single-letter middle initials."""
    tokens = []
    for token in middle.split():
        if len(token) == 1 and token.isalpha():
            tokens.append(f"{token}.")
        else:
            tokens.append(token)
    return " ".join(tokens)


def standardize_suffix(
    suffix: str,
    *,
    dotted_suffixes: Sequence[str] = DEFAULT_DOTTED_SUFFIXES,
) -> str:
    """Ensure configured abbreviated suffixes carry trailing periods."""
    if not suffix or not dotted_suffixes:
        return suffix.strip()
    if tuple(dotted_suffixes) == DEFAULT_DOTTED_SUFFIXES:
        pattern = _RE_DEFAULT_DOTTED_SUFFIX
    else:
        escaped = "|".join(re.escape(s.rstrip(".")) for s in dotted_suffixes if s)
        pattern = re.compile(rf"\b({escaped})\b(?!\.)", flags=re.IGNORECASE)
    return pattern.sub(r"\1.", suffix).strip()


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
        relation=hygiene.relation,
        relative=hygiene.relative,
        census_last=census_normalize(norm_last),
        surname_parts=split_hybrid_surname(norm_last),
        is_organization=hygiene.is_organization,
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

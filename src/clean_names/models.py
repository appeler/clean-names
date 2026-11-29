"""Data models for cleaned and parsed human names."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CleanedName:
    """Structured components extracted from a raw name string."""

    first: str
    middle: str
    last: str
    roman_numeral: str = ""
    title: str = ""
    suffix: str = ""
    nickname: str = ""
    annotations: tuple[str, ...] = ()
    census_last: str = ""
    surname_parts: tuple[str, ...] = ()
    is_organization: bool = False
    parser_used: str = "nameparser"
    model_score: float | None = None

    @property
    def dedup_key(self) -> tuple[str, str, str]:
        """Case-insensitive deduplication key matching historical behavior."""
        last_key = (
            f"{self.last.lower()} {self.roman_numeral.lower()}".strip()
            if self.roman_numeral
            else self.last.lower()
        )
        return (self.first.lower(), self.middle.lower(), last_key)

    def to_output_dict(self) -> dict[str, str]:
        """Format parsed components into the historical CSV output columns."""
        return {
            "FirstName": self.first.upper(),
            "MiddleInitial/Name": self.middle.upper(),
            "LastName": self.last,
            "RomanNumeral": self.roman_numeral.upper(),
            "Title": self.title.upper(),
            "Suffix": self.suffix.upper(),
        }

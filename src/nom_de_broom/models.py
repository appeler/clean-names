"""Data models for cleaned and parsed human names."""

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

    relation: str = ""
    relative: str = ""

    @property
    def dedup_key(self) -> tuple[str, str, str, str, str]:
        """Case-insensitive deduplication key preserving generational distinctions."""
        gen_parts = [
            p
            for p in (
                self.roman_numeral.lower(),
                self.suffix.strip().rstrip(".").lower(),
            )
            if p
        ]
        last_key = (
            f"{self.last.lower()} {' '.join(gen_parts)}".strip()
            if gen_parts
            else self.last.lower()
        )
        return (
            self.first.lower(),
            self.middle.lower(),
            last_key,
            self.relation,
            " ".join(self.relative.casefold().split()),
        )

    def to_output_dict(self) -> dict[str, str]:
        """Format parsed components into the historical CSV output columns."""
        return {
            "FirstName": self.first.upper(),
            "MiddleInitial/Name": self.middle.upper(),
            "LastName": self.last,
            "RomanNumeral": self.roman_numeral.upper(),
            "Title": self.title.upper(),
            "Suffix": self.suffix.upper(),
            "Relation": self.relation,
            "Relative": self.relative,
        }

"""Deterministic rule-based parser backend built on nameparser>=3.0."""

from __future__ import annotations

from collections.abc import Sequence

import nameparser

from clean_names.hygiene import HygieneResult
from clean_names.models import CleanedName
from clean_names.parsers.base import ROMAN_NUMERALS, build_cleaned_name

_ADHOC_FIRST_TITLES = frozenset({"POPE", "BARON", "MAHDI"})
_COURTESY_TITLES = frozenset({"MR", "MS", "MRS"})
_GENERATION_WORDS = frozenset({"JR", "SR"}) | ROMAN_NUMERALS

# Unambiguous honorifics that legitimately precede a comma-inverted surname
# (e.g. "Dr. Smith, John"). Other title-like words before a comma (e.g.
# "GOODMAN SMITH, JANE", "Pastor Parejo, Alfredo") belong to the surname.
_UNAMBIGUOUS_HONORIFICS = frozenset(
    {
        "AMB",
        "ATTY",
        "BR",
        "CAPT",
        "COL",
        "DAME",
        "DR",
        "FR",
        "GEN",
        "GOV",
        "HON",
        "LADY",
        "LT",
        "MISS",
        "MR",
        "MRS",
        "MS",
        "MX",
        "PRES",
        "PROF",
        "REP",
        "REV",
        "SEN",
        "SGT",
        "SIR",
    }
)


class NameparserBackend:
    """Rule-based parser using nameparser.parse with voter/DIME edge-case fixes."""

    name = "nameparser"

    def parse_one(self, hygiene: HygieneResult) -> CleanedName:
        """Parse a single normalized name string deterministically."""
        if hygiene.last_only:
            return build_cleaned_name(
                first="",
                middle="",
                last=hygiene.cleaned,
                hygiene=hygiene,
                parser_used=self.name,
            )

        parsed = nameparser.parse(hygiene.cleaned)
        # Re-parse "SMITH, JR., JOHN" where the given name landed in suffix.
        comma_suffixes = [p.strip() for p in parsed.suffix.split(",") if p.strip()]
        if len(comma_suffixes) >= 2 and not parsed.given and parsed.family:
            reordered = (
                f"{parsed.family}, {' '.join(comma_suffixes[1:])}, {comma_suffixes[0]}"
            )
            parsed = nameparser.parse(reordered)
        first = parsed.given
        middle = parsed.middle
        last = parsed.family
        title = parsed.title
        roman = ""

        if title and "," in hygiene.cleaned:
            pre_comma = hygiene.cleaned.split(",", 1)[0].strip()
            title_key = title.rstrip(".").upper()
            if (
                pre_comma.upper().startswith(title.upper())
                and title_key not in _UNAMBIGUOUS_HONORIFICS
            ):
                last = f"{title} {last}".strip()
                title = ""

        middle_tokens = middle.split()
        suffix_text = parsed.suffix

        # "JOHN SMITH MR" or "JR., WILLIAM PASCRELL" can leave a courtesy title
        # or generation word in `last` while the real surname sits at the end
        # of `middle`. Guard against actual surnames like "Vi" by requiring a
        # trailing period or multi-character uppercase for generation words.
        bare_last = last.rstrip(".").upper()
        if middle_tokens and bare_last in _COURTESY_TITLES:
            title, last = last, middle_tokens.pop()
        elif (
            middle_tokens
            and bare_last in _GENERATION_WORDS
            and (last.endswith(".") or (len(last) > 1 and last.isupper()))
        ):
            suffix_text = ", ".join(p for p in (last, suffix_text) if p)
            last = middle_tokens.pop()

        suffix_parts: list[str] = []
        for token in suffix_text.split(","):
            kept_words: list[str] = []
            for word in token.split():
                if word.upper() in ROMAN_NUMERALS:
                    roman = word.upper()
                else:
                    kept_words.append(word)
            if kept_words:
                suffix_parts.append(" ".join(kept_words))
        suffix = ", ".join(suffix_parts)

        if middle_tokens:
            trailing = middle_tokens[-1].strip().rstrip(".")
            if len(middle_tokens) > 1 and trailing.upper() in ROMAN_NUMERALS:
                roman = trailing.upper()
                middle_tokens.pop()
            elif trailing.lower() in {"mr", "ms"}:
                title = trailing
                middle_tokens.pop()
        middle = " ".join(middle_tokens)

        if title.upper() in _ADHOC_FIRST_TITLES:
            first = f"{title} {first}".strip()
            title = ""

        return build_cleaned_name(
            first=first,
            middle=middle,
            last=last,
            hygiene=hygiene,
            roman_numeral=roman,
            title=title,
            suffix=suffix,
            nickname=parsed.nickname,
            parser_used=self.name,
            model_score=None,
        )

    def parse_batch(self, items: Sequence[HygieneResult]) -> list[CleanedName]:
        """Parse a batch of normalized names deterministically."""
        return [self.parse_one(item) for item in items]

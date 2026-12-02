"""Deterministic rule-based parser backend built on nameparser>=3.0."""

from collections.abc import Sequence

import nameparser

from nom_de_broom.hygiene import HygieneResult
from nom_de_broom.models import CleanedName
from nom_de_broom.parsers.base import ROMAN_NUMERALS, build_cleaned_name

_COURTESY_TITLES = frozenset({"MR", "MS", "MRS"})
_GENERATION_WORDS = frozenset({"JR", "SR", "II", "III", "IV"})

# Unambiguous English and international honorifics (informed by
# opensanctions/rigour's MIT-licensed stopwords list). Words outside this set
# that nameparser tags as titles (e.g. "Goodman", "Pastor", "Pope", "Baron")
# are treated as name tokens when they occupy a name slot.
_UNAMBIGUOUS_HONORIFICS = frozenset(
    {
        "AMB",
        "ATTY",
        "BR",
        "CAPT",
        "COL",
        "DAME",
        "DOTT",
        "DOTTORE",
        "DR",
        "FR",
        "FRAU",
        "GEN",
        "GOV",
        "HERR",
        "HON",
        "LADY",
        "LT",
        "MADAME",
        "MISS",
        "MME",
        "MONSIEUR",
        "MR",
        "MRS",
        "MS",
        "MX",
        "PRES",
        "PROF",
        "REP",
        "REV",
        "SEN",
        "SENOR",
        "SENORA",
        "SENORITA",
        "SGT",
        "SIR",
        "SRA",
        "SRTA",
    }
)


def _is_unambiguous_honorific(title: str) -> bool:
    tokens = [
        tok.rstrip(".").upper()
        for tok in title.split()
        if tok.lower() not in {"and", "&"}
    ]
    return bool(tokens) and all(tok in _UNAMBIGUOUS_HONORIFICS for tok in tokens)


def _repair_nameparser_quirks(
    hygiene: HygieneResult,
    parsed: nameparser.ParsedName,
) -> tuple[str, str, str, str, str, str]:
    """Repair known structural quirks in nameparser 3.x output."""
    # "SMITH, JR., JOHN": given name landed after the suffix comma.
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

    # Recover non-honorific title-like words (e.g. "GOODMAN SMITH, JANE",
    # "Pastor Parejo, Alfredo", "Baron Trump", "Pope Smith").
    if title and not _is_unambiguous_honorific(title):
        if "," in hygiene.cleaned:
            pre_comma = hygiene.cleaned.split(",", 1)[0].strip()
            if pre_comma.upper().startswith(title.upper()):
                last = f"{title} {last}".strip()
                title = ""
        elif not first and last:
            first, title = title, ""
        elif first and not last:
            first, last, title = title, first, ""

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
        raw_trailing = middle_tokens[-1].strip()
        trailing = raw_trailing.rstrip(".")
        if (
            len(middle_tokens) > 1
            and not raw_trailing.endswith(".")
            and len(trailing) > 1
            and trailing.upper() in ROMAN_NUMERALS
        ):
            roman = trailing.upper()
            middle_tokens.pop()
        elif trailing.lower() in {"mr", "ms"}:
            title = trailing
            middle_tokens.pop()
    middle = " ".join(middle_tokens)

    return first, middle, last, roman, title, suffix


class NameparserBackend:
    """Rule-based parser using nameparser.parse with structural quirk repairs."""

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
        first, middle, last, roman, title, suffix = _repair_nameparser_quirks(
            hygiene, parsed
        )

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

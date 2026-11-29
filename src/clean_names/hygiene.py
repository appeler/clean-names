"""Pre-parse name hygiene, Census normalization, and hybrid surname splitting."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Zero-width characters are deleted (not turned into spaces) so embedded
# markers like "Jo\u200bhn" stay one token; control chars become spaces.
_RE_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_RE_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

# Curly quotes and typographic dashes normalized before extraction.
_CHAR_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
        "\u00a0": " ",
    }
)

_RE_PARENS = re.compile(r"\(([^()]*)\)")
_RE_BRACKETS = re.compile(r"\[([^\[\]]*)\]")
_RE_DOUBLE_QUOTED = re.compile(r'"([^"]+)"')
# Require non-word boundaries around single quotes so internal apostrophes
# in surnames like "O'Brien, D'Angelo" are never mistaken for quoted nicknames.
_RE_SINGLE_QUOTED = re.compile(r"(?<!\w)'([^']+)'(?!\w)")
# Fix stray space after apostrophe prefixes in voter files (e.g. "D' Oyen" -> "D'Oyen").
_RE_APOS_PREFIX_SPACE = re.compile(r"\b([A-Za-z])'\s+([A-Za-z])")
_RE_COMMA_NO_SPACE = re.compile(r",(?=\S)")
_RE_MULTI_SPACE = re.compile(r"\s+")
_RE_NON_ALNUM = re.compile(r"[^A-Z0-9]")
# Split joint names on '&' or '/' while avoiding "c/o" and "N/A".
_RE_JOINT_SPLIT = re.compile(
    r"\s*(?:&|(?<!\bc)(?<!\bn)/(?!o\b)(?!a\b))\s*", flags=re.IGNORECASE
)

PLACEHOLDER_STRINGS = frozenset(
    {
        "",
        "N/A",
        "NA",
        "N A",
        "NONE",
        "NULL",
        "NIL",
        "NAN",
        "UNKNOWN",
        "UNK",
        "REDACTED",
        "REFUSED",
        "ANONYMOUS",
        "TBD",
        "TBA",
        "PENDING",
        "MISSING",
        "NOT APPLICABLE",
        "NOT AVAILABLE",
        "NOT PROVIDED",
        "NOT GIVEN",
        "NO NAME",
    }
)

# Surname particles that bind to the following token rather than forming an
# independent surname component (e.g. "De La Cruz" -> "DELACRUZ", "Van Der Meer").
SURNAME_PARTICLES = frozenset(
    {
        "AL",
        "ABU",
        "BEN",
        "BIN",
        "DA",
        "DAL",
        "DAS",
        "DE",
        "DEL",
        "DELA",
        "DELLA",
        "DEN",
        "DER",
        "DI",
        "DO",
        "DOS",
        "DU",
        "EL",
        "FITZ",
        "IBN",
        "LA",
        "LAS",
        "LE",
        "LES",
        "LO",
        "LOS",
        "MAC",
        "MC",
        "O",
        "SAINT",
        "SAN",
        "SANTA",
        "SANTO",
        "ST",
        "TEN",
        "TER",
        "VAN",
        "VON",
    }
)


@dataclass(frozen=True, slots=True)
class HygieneResult:
    """Output of pre-parse normalization for a single person-name slice."""

    raw: str
    cleaned: str
    nicknames: tuple[str, ...] = ()
    annotations: tuple[str, ...] = ()
    is_placeholder: bool = False
    last_only: bool = False


def normalize_unicode(text: str) -> str:
    """Normalize Unicode compatibility forms, curly punctuation, and control chars."""
    if text.isascii():
        cleaned = _RE_CONTROL.sub(" ", text)
        return " ".join(cleaned.split())
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.translate(_CHAR_TRANSLATION)
    normalized = _RE_ZERO_WIDTH.sub("", normalized)
    normalized = _RE_CONTROL.sub(" ", normalized)
    return _RE_MULTI_SPACE.sub(" ", normalized).strip()


def fold_to_ascii(text: str) -> str:
    """Fold diacritics to plain ASCII characters (e.g. 'García' -> 'Garcia')."""
    if text.isascii():
        return text
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.encode("ascii", "ignore").decode("ascii")


def is_placeholder(text: str) -> bool:
    """Return True if the string is blank, a sentinel placeholder, or has no letters."""
    compact = " ".join(text.split()).upper()
    if compact in PLACEHOLDER_STRINGS:
        return True
    return not any(ch.isalpha() for ch in compact)


def census_normalize(name: str) -> str:
    """Normalize a name string to U.S. Census surname-table convention.

    Follows Word et al. (2007) / Comenetz (2016): fold diacritics to ASCII,
    uppercase, and strip all punctuation and internal spaces (e.g.
    ``"De La Cruz"`` -> ``"DELACRUZ"``, ``"Smith-Jones"`` -> ``"SMITHJONES"``).
    """
    if name.isascii() and name.isalnum():
        return name.upper()
    ascii_upper = fold_to_ascii(normalize_unicode(name)).upper()
    return _RE_NON_ALNUM.sub("", ascii_upper)


def split_hybrid_surname(surname: str) -> tuple[str, ...]:
    """Decompose a hyphenated or compound surname into Census-normalized components.

    Hyphenated segments are treated as distinct surname components, while
    whitespace-separated surname particles (``DE``, ``DE LA``, ``VAN DER``,
    ``MC``, ``ST``, etc.) stay attached to the following token:

    - ``"Kennedy-Wall"`` -> ``("KENNEDY", "WALL")``
    - ``"Caraballo Santiago"`` -> ``("CARABALLO", "SANTIAGO")``
    - ``"De La Cruz"`` -> ``("DELACRUZ",)``
    - ``"Van Der Meer"`` -> ``("VANDERMEER",)``
    - ``"Torres O'Connor"`` -> ``("TORRES", "OCONNOR")``
    """
    if not surname:
        return ()
    if surname.isascii() and surname.isalnum():
        return (surname.upper(),)
    normalized = normalize_unicode(surname)
    if not normalized:
        return ()

    normalized = _RE_APOS_PREFIX_SPACE.sub(r"\1'\2", normalized)
    components: list[str] = []

    for hyphen_chunk in normalized.split("-"):
        tokens = [tok for tok in hyphen_chunk.strip().split() if tok]
        if not tokens:
            continue

        grouped: list[str] = []
        pending_particles: list[str] = []
        for idx, token in enumerate(tokens):
            token_key = census_normalize(token)
            if not token_key:
                continue
            # Skip Spanish/Portuguese surname conjunctions ("Ortega y Gasset",
            # "De Mello e Silva") when they sit between two surname tokens.
            if (
                token_key in {"Y", "E"}
                and grouped
                and not pending_particles
                and idx + 1 < len(tokens)
            ):
                continue
            if token_key in SURNAME_PARTICLES:
                pending_particles.append(token_key)
            else:
                grouped.append("".join([*pending_particles, token_key]))
                pending_particles.clear()

        if pending_particles:
            tail = "".join(pending_particles)
            if grouped:
                grouped[-1] = f"{grouped[-1]}{tail}"
            else:
                grouped.append(tail)

        for comp in grouped:
            if comp:
                components.append(comp)

    return tuple(components)


def _split_joint(text: str) -> list[str]:
    parts = [p.strip() for p in _RE_JOINT_SPLIT.split(text) if p.strip()]
    if len(parts) <= 1:
        return [text]

    # Propagate shared surname for "Smith, John & Jane"
    # -> ["Smith, John", "Smith, Jane"].
    first_part = parts[0]
    if "," in first_part:
        shared_last, _ = first_part.split(",", 1)
        shared_last = shared_last.strip()
        if shared_last:
            propagated = [first_part]
            for part in parts[1:]:
                if "," not in part and len(part.split()) == 1:
                    propagated.append(f"{shared_last}, {part}")
                else:
                    propagated.append(part)
            return propagated
    return parts


def _extract_matches(pattern: re.Pattern[str], text: str) -> tuple[str, list[str]]:
    found: list[str] = []

    def _collect(match: re.Match[str]) -> str:
        val = match.group(1).strip()
        if val:
            found.append(val)
        return " "

    cleaned = pattern.sub(_collect, text)
    return cleaned, found


def normalize_raw_name(
    raw: str,
    *,
    split_joint: bool = True,
) -> list[HygieneResult]:
    """Run pre-parse hygiene on a raw name string.

    Extracts parenthetical/bracketed annotations and quoted nicknames without
    corrupting internal apostrophes, fixes common punctuation/spacing defects,
    detects placeholder values, and optionally splits joint names.
    """
    normalized = normalize_unicode(raw)
    if is_placeholder(normalized):
        return [HygieneResult(raw=raw, cleaned="", is_placeholder=True)]

    # Extract outer parenthetical/bracket annotations BEFORE joint-name
    # splitting so "(D/CA)" or "(A & B)" is never split across two people.
    stripped, outer_paren = _extract_matches(_RE_PARENS, normalized)
    stripped, outer_bracket = _extract_matches(_RE_BRACKETS, stripped)
    outer_annotations = [*outer_paren, *outer_bracket]

    slices = _split_joint(stripped) if split_joint else [stripped]
    results: list[HygieneResult] = []

    for piece in slices:
        text, paren_annots = _extract_matches(_RE_PARENS, piece)
        text, bracket_annots = _extract_matches(_RE_BRACKETS, text)
        text, dq_nicks = _extract_matches(_RE_DOUBLE_QUOTED, text)
        text, sq_nicks = _extract_matches(_RE_SINGLE_QUOTED, text)

        annotations = [*outer_annotations, *paren_annots, *bracket_annots]
        nicknames = [*dq_nicks, *sq_nicks]

        text = _RE_APOS_PREFIX_SPACE.sub(r"\1'\2", text)
        text = _RE_COMMA_NO_SPACE.sub(", ", text)
        text = _RE_MULTI_SPACE.sub(" ", text).strip()

        # Detect "LAST, (none)" / "LAST," where the given-name side of a comma
        # was empty or a placeholder so callers keep the surviving token in last.
        last_only = False
        if "," in text:
            left, right = text.split(",", 1)
            if left.strip() and is_placeholder(right):
                text = left.strip(" ,;")
                last_only = True
        text = text.strip(" ,;")

        if is_placeholder(text):
            results.append(
                HygieneResult(
                    raw=piece,
                    cleaned="",
                    nicknames=tuple(nicknames),
                    annotations=tuple(annotations),
                    is_placeholder=True,
                )
            )
            continue

        results.append(
            HygieneResult(
                raw=piece,
                cleaned=text,
                nicknames=tuple(nicknames),
                annotations=tuple(annotations),
                is_placeholder=False,
                last_only=last_only,
            )
        )

    return results

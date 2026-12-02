"""Pre-parse name hygiene, Census normalization, and hybrid surname splitting."""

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
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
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

# Slash markers occur in electoral rolls, sometimes after initials or an extra
# separator ("A.K.S/O RAM", "JANKI /W/O BHARTHA"). C/O is a mailing marker.
_RELATIONS = {
    "s": "son of",
    "d": "daughter of",
    "w": "wife of",
    "son": "son of",
    "daughter": "daughter of",
    "wife": "wife of",
    "पुत्र": "son of",
    "पुत्री": "daughter of",
    "पत्नी": "wife of",
}
_RELATION = re.compile(
    r"(?<![\w/])(?:/\s*)?(?:(?P<code>[SDW])\s*/\s*[O0]|"
    r"(?P<word>son|daughter|wife)\s+of|(?P<hindi>पुत्री?|पत्नी))"
    r"(?:\s*[.:-]\s*|\s+)(?=[\"']?[^\W\d_])",
    re.IGNORECASE,
)


_NOTE_OR_QUOTE = re.compile(
    "|".join(
        p.pattern
        for p in (_RE_PARENS, _RE_BRACKETS, _RE_DOUBLE_QUOTED, _RE_SINGLE_QUOTED)
    )
)


def _split_relation(text: str) -> tuple[str, str, str]:
    for match in _RELATION.finditer(text):
        # A label inside a nickname or an unrelated note belongs to that text.
        note = next(
            (
                m
                for m in _NOTE_OR_QUOTE.finditer(text)
                if m.start() <= match.start() < m.end()
            ),
            None,
        )
        if note is None:
            subject = text[: match.start()].rstrip(" ,")
            relative = text[match.end() :]
        elif note[0][0] in "([" and not text[note.start() + 1 : match.start()].strip():
            subject = (text[: note.start()] + " " + text[note.end() :]).strip()
            relative = text[match.end() : note.end() - 1]
        else:
            continue
        if subject and relative.strip():
            label = next(value for value in match.groups() if value)
            return subject, _RELATIONS[label.casefold()], relative.strip()
    return text, "", ""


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
        "DO NOT USE",
        "TEST",
        "DUMMY",
    }
)

# Unambiguous structural non-person / organization markers common in donor,
# FEC/DIME, and administrative name columns (legal entity suffixes, political
# committees, estates, trusts). General org-vs-person disambiguation (e.g.
# "Apple" vs "Apple Martin") is an NER problem and intentionally out of scope.
_RE_ORG_MARKER = re.compile(
    r"(?:\b(?:LLC|INC|CORP|CORPORATION|LLP|LP|LTD|PLLC|PAC|COMMITTEE|"
    r"FOUNDATION|ASSOCIATION|COALITION|ENTERPRISES|HOLDINGS|PARTNERS|"
    r"TRUST|FUND|COMPANY)\b"
    r"|\b(?:L\.L\.C\.|L\.L\.P\.|INC\.|CORP\.|LTD\.|P\.C\.)(?=$|[\s,;)\]])"
    r"|\b(?:CREDIT|LABOR|TRADE|WORKERS|TEACHERS|STUDENT|FEDERAL)\s+UNION\b"
    r"|\bUNION\s+OF\b"
    r"|\b(?:FRIENDS OF|ESTATE OF|COMMITTEE TO|CITIZENS FOR|AMERICANS FOR|"
    r"PEOPLE FOR|VOTERS FOR|C/O)\b"
    r"|\bFOR\s+(?:CONGRESS|SENATE|PRESIDENT|GOVERNOR|MAYOR|ASSEMBLY|HOUSE)\b)",
    flags=re.IGNORECASE,
)

_COUPLE_HONORIFICS = frozenset(
    {"MR", "MRS", "MS", "MISS", "MX", "DR", "PROF", "REV", "SEN", "REP", "HON"}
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
    is_organization: bool = False
    relation: str = ""
    relative: str = ""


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
    stripped = " ".join(text.split()).strip("<>[](){}*_-~?!.;: ")
    compact = stripped.upper()
    if compact in PLACEHOLDER_STRINGS:
        return True
    return not any(ch.isalpha() for ch in compact)


def is_organization(text: str) -> bool:
    """Return True if ``text`` carries an unambiguous non-person/entity marker.

    Catches legal suffixes (``LLC``, ``Inc.``, ``Corp.``), political committees
    (``Friends of ...``, ``... for Congress``, ``PAC``), estates, and trusts.
    """
    if not text:
        return False
    return bool(_RE_ORG_MARKER.search(text))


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


def _looks_like_given_only(part: str) -> bool:
    """Return True for 'Jane' or 'Jane B.' (given + initial), False for 'Jane Doe'."""
    tokens = part.split()
    if len(tokens) == 1:
        return True
    if len(tokens) == 2:
        second = tokens[1].rstrip(".")
        return len(second) == 1 and second.isalpha()
    return False


def _split_top_level_joint(text: str) -> list[str]:
    """Split on '&' or '/' only outside parentheses, brackets, and quotes."""
    parts: list[str] = []
    start = 0
    paren_depth = 0
    bracket_depth = 0
    in_double = False
    in_single = False
    protected_slashes = {
        i
        for marker in _RELATION.finditer(text)
        for i in range(marker.start(), marker.end())
        if text[i] == "/"
    }
    n = len(text)

    for i, ch in enumerate(text):
        if ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "'" and not in_double:
            prev_word = i > 0 and text[i - 1].isalnum()
            next_word = i + 1 < n and text[i + 1].isalnum()
            if not (prev_word and next_word):
                in_single = not in_single
        elif not in_double and not in_single:
            if ch == "(":
                paren_depth += 1
            elif ch == ")" and paren_depth > 0:
                paren_depth -= 1
            elif ch == "[":
                bracket_depth += 1
            elif ch == "]" and bracket_depth > 0:
                bracket_depth -= 1
            elif paren_depth == 0 and bracket_depth == 0 and ch in {"&", "/"}:
                if i in protected_slashes:
                    continue
                if ch == "/":
                    # Skip "c/o" and "N/A".
                    before = text[:i].rstrip().lower()
                    after = text[i + 1 :].lstrip().lower()
                    is_co_or_na = (before.endswith("c") and after.startswith("o")) or (
                        before.endswith("n") and after.startswith("a")
                    )
                    if (
                        is_co_or_na
                        and (len(before) == 1 or not before[-2].isalnum())
                        and (len(after) == 1 or not after[1].isalnum())
                    ):
                        continue
                piece = text[start:i].strip()
                if piece:
                    parts.append(piece)
                start = i + 1

    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _split_joint(text: str) -> list[str]:
    parts = _split_top_level_joint(text)
    if len(parts) <= 1:
        return [text]

    # Do not split couple prefixes like "Mr. & Mrs. John Smith" into two rows.
    if parts[0].rstrip(".").upper() in _COUPLE_HONORIFICS:
        return [text]

    # Propagate shared surname for "Smith, John & Jane" and
    # "Smith, John A. & Jane B.", without overwriting "Smith, John & Jane Doe"
    # or turning placeholders ("Smith, Jane & UNKNOWN") into surname-only rows.
    first_part = parts[0]
    if "," in first_part:
        shared_last, _ = first_part.split(",", 1)
        shared_last = shared_last.strip()
        if shared_last:
            propagated = [first_part]
            for part in parts[1:]:
                stripped_part, _ = _extract_matches(_RE_PARENS, part)
                stripped_part, _ = _extract_matches(_RE_BRACKETS, stripped_part)
                stripped_part, _, _ = _split_relation(stripped_part)
                stripped_part = stripped_part.strip()
                if is_placeholder(stripped_part):
                    continue
                if "," not in stripped_part and _looks_like_given_only(stripped_part):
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

    # Do not split organizations containing '&' (e.g. "Smith & Sons LLC").
    should_split = split_joint and not is_organization(normalized)
    slices = _split_joint(normalized) if should_split else [normalized]
    results: list[HygieneResult] = []

    for piece in slices:
        if is_organization(piece):
            subject, relation, relative = piece, "", ""
        else:
            subject, relation, relative = _split_relation(piece)
        text, paren_annots = _extract_matches(_RE_PARENS, subject)
        text, bracket_annots = _extract_matches(_RE_BRACKETS, text)
        text, dq_nicks = _extract_matches(_RE_DOUBLE_QUOTED, text)
        text, sq_nicks = _extract_matches(_RE_SINGLE_QUOTED, text)

        annotations = [*paren_annots, *bracket_annots]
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
                is_organization=is_organization(text),
                relation=relation,
                relative=relative,
            )
        )

    return results

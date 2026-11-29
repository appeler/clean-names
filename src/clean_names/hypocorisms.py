"""Shared English hypocorism (nickname <-> canonical first name) table.

Used in two directions:
- Forward (``canonicalize_first_name`` / ``canonical_names``): map nicknames
  like ``"Bob"`` -> ``"ROBERT"`` for opt-in deduplication in ``clean-names``.
  Ambiguous nicknames (e.g. ``"Al"`` -> ``ALBERT`` / ``ALFRED``, ``"Pat"`` ->
  ``PATRICIA`` / ``PATRICK``) are never silently collapsed.
- Reverse (``get_nicknames``): expand canonical names like ``"Elizabeth"`` ->
  ``("BETSY", "LIZ")`` for corpus search augmentation in ``search-names``.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from clean_names.hygiene import fold_to_ascii, normalize_unicode

# Split "Canonical - Nickname" on a spaced hyphen first so hyphenated names
# like "Mary-Jane - MJ" keep their internal hyphen intact.
_RE_MAPPING_SEP = re.compile(r"\s+-\s*|\s*-\s+")

# Canonical -> nicknames mapping, unified from appeler/search-names.
_DEFAULT_ENTRIES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("ALFRED",), ("AL",)),
    (("ALBERT",), ("AL",)),
    (("ANDREW",), ("ANDY",)),
    (("ANGELA",), ("ANGIE",)),
    (("ANTHONY",), ("TONY",)),
    (("BENJAMIN",), ("BEN",)),
    (("BERNARD",), ("BERNIE",)),
    (("BRADLEY",), ("BRAD",)),
    (("CARMICHAEL",), ("MIKE",)),
    (("CHARLES",), ("CHARLIE", "CHUCK")),
    (("CHESTER",), ("CHET",)),
    (("CHRISTOPHER",), ("CHRIS",)),
    (("CLIFFORD",), ("CLIFF",)),
    (("DAVID",), ("DAVE",)),
    (("DONALD",), ("DON",)),
    (("DOUGLAS",), ("DOUG",)),
    (("DWIGHT",), ("IKE",)),
    (("EDWARD",), ("ED",)),
    (("ELIZABETH",), ("BETSY", "LIZ")),
    (("ERNEST",), ("ERNIE",)),
    (("EUGENE",), ("GENE",)),
    (("FREDERICK",), ("FRED",)),
    (("GILBERT",), ("GIL",)),
    (("GREGORY",), ("GREG",)),
    (("GWENDOLYN",), ("GWEN",)),
    (("JAMES",), ("JAMIE", "JIM")),
    (("JEFFREY",), ("JEFF",)),
    (("JEFFERSON",), ("JEFF",)),
    (("JONATHAN",), ("JON",)),
    (("JOSEPH",), ("JOE",)),
    (("JOSHUA",), ("JOSH",)),
    (("KATHLEEN",), ("KATHY",)),
    (("KENNETH",), ("KEN", "KENNY")),
    (("LOUIS",), ("LOUIE",)),
    (("MATTHEW", "MATHEW"), ("MATT",)),
    (("MARTIN",), ("MARTY",)),
    (("MICHAEL",), ("MIKE",)),
    (("PATRICK",), ("PAT",)),
    (("PATRICIA",), ("PAT",)),
    (("PETER",), ("PETE",)),
    (("PHILIP",), ("PHIL",)),
    (("RICHARD",), ("DICK", "RICK")),
    (("ROBERT",), ("BOB", "BOBBY", "ROB")),
    (("RONALD",), ("RON",)),
    (("RUDOLPH",), ("RUDY",)),
    (("STANLEY",), ("STAN",)),
    (("STEVEN", "STEPHEN", "STEVAN"), ("STEVE",)),
    (("TIMOTHY",), ("TIM",)),
    (("THADDEUS",), ("THAD",)),
    (("THOMAS",), ("TOM",)),
    (("VERNON",), ("VERN",)),
    (("WALTER",), ("WALT",)),
    (("WESLEY",), ("WES",)),
    (("WILLIAM",), ("BILL", "BILLY")),
)


def _norm_token(value: str) -> str:
    return fold_to_ascii(normalize_unicode(value)).strip().upper()


@dataclass(frozen=True, slots=True)
class HypocorismTable:
    """Bidirectional lookup table between canonical given names and nicknames."""

    canonical_to_nicknames: Mapping[str, tuple[str, ...]]
    nickname_to_canonicals: Mapping[str, tuple[str, ...]]

    @classmethod
    def from_pairs(
        cls,
        entries: Iterable[tuple[Iterable[str], Iterable[str]]],
    ) -> HypocorismTable:
        """Build a normalized bidirectional table from ``(canonicals, nicknames)``."""
        c2n: dict[str, set[str]] = defaultdict(set)
        n2c: dict[str, set[str]] = defaultdict(set)
        for canonicals, nicknames in entries:
            norm_cans = [_norm_token(c) for c in canonicals if _norm_token(c)]
            norm_nicks = [_norm_token(n) for n in nicknames if _norm_token(n)]
            for can in norm_cans:
                for nick in norm_nicks:
                    c2n[can].add(nick)
                    n2c[nick].add(can)
        return cls(
            canonical_to_nicknames={k: tuple(sorted(v)) for k, v in c2n.items()},
            nickname_to_canonicals={k: tuple(sorted(v)) for k, v in n2c.items()},
        )

    def nicknames_for(self, first_name: str) -> tuple[str, ...]:
        """Return known nicknames for a canonical first name (uppercase)."""
        return self.canonical_to_nicknames.get(_norm_token(first_name), ())

    def canonicals_for(self, nickname: str) -> tuple[str, ...]:
        """Return all canonical first names associated with a nickname."""
        return self.nickname_to_canonicals.get(_norm_token(nickname), ())

    def canonicalize(self, first_name: str) -> str:
        """Return unambiguous canonical name for a nickname, else uppercased input."""
        normalized = normalize_unicode(first_name).strip().upper()
        if not normalized:
            return ""
        ascii_key = _norm_token(first_name)
        if not ascii_key:
            return normalized
        candidates = self.nickname_to_canonicals.get(ascii_key, ())
        if len(candidates) == 1:
            return candidates[0]
        return normalized


DEFAULT_HYPOCORISMS = HypocorismTable.from_pairs(_DEFAULT_ENTRIES)


def load_hypocorism_table(path: str | Path) -> HypocorismTable:
    """Load a ``Canonical1, Canonical2 - Nick1, Nick2`` file into a HypocorismTable."""
    entries: list[tuple[list[str], list[str]]] = []
    file_path = Path(path)
    with file_path.open(encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "-" not in line:
                continue
            parts = _RE_MAPPING_SEP.split(line, maxsplit=1)
            if len(parts) == 2:
                left, right = parts
            else:
                left, right = line.split("-", 1)
            canonicals = [part.strip() for part in left.split(",") if part.strip()]
            nicknames = [part.strip() for part in right.split(",") if part.strip()]
            if canonicals and nicknames:
                entries.append((canonicals, nicknames))
    return HypocorismTable.from_pairs(entries)


def get_nicknames(
    first_name: str,
    *,
    table: HypocorismTable = DEFAULT_HYPOCORISMS,
) -> tuple[str, ...]:
    """Return known nicknames for a canonical first name."""
    return table.nicknames_for(first_name)


def canonical_names(
    nickname: str,
    *,
    table: HypocorismTable = DEFAULT_HYPOCORISMS,
) -> tuple[str, ...]:
    """Return all canonical first names associated with a nickname."""
    return table.canonicals_for(nickname)


def canonicalize_first_name(
    first_name: str,
    *,
    table: HypocorismTable = DEFAULT_HYPOCORISMS,
) -> str:
    """Canonicalize an unambiguous nickname (e.g. ``'Bob'`` -> ``'ROBERT'``)."""
    return table.canonicalize(first_name)

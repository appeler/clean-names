"""Bidirectional first-name hypocorism (nickname <-> canonical) tables.

Ships curated English and Spanish mappings as typed JSON package data
(``nom_de_broom/data/hypocorisms.json``) loaded lazily on first use, and supports
loading larger CSVs built by ``scripts/build_hypocorisms.py`` or plain
``Canonical - Nick1, Nick2`` text files.
"""

import csv
import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from types import MappingProxyType
from typing import Any, Self

from nom_de_broom.hygiene import fold_to_ascii, normalize_unicode

_RE_MAPPING_SEP = re.compile(r"\s+-\s*")
_SUPPORTED_LANGUAGES = frozenset({"en", "es"})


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
    ) -> Self:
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
            canonical_to_nicknames=MappingProxyType(
                {k: tuple(sorted(v)) for k, v in c2n.items()}
            ),
            nickname_to_canonicals=MappingProxyType(
                {k: tuple(sorted(v)) for k, v in n2c.items()}
            ),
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
        if ascii_key in self.canonical_to_nicknames:
            return ascii_key
        return normalized


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() == "true"


def _load_hypocorisms_rows(
    rows: Iterable[Mapping[str, Any]],
    *,
    dedup_only: bool = False,
    include_archaic: bool = False,
    allowed_langs: set[str] | None = None,
) -> HypocorismTable:
    raw_edges: list[tuple[str, str, bool]] = []
    for row in rows:
        lang = str(row.get("lang") or "").strip().lower()
        if allowed_langs is not None and lang not in allowed_langs:
            continue
        is_archaic = _parse_bool(row.get("is_archaic"))
        dedup_safe = _parse_bool(row.get("dedup_safe"))
        if is_archaic and not include_archaic:
            continue
        can = _norm_token(str(row.get("canonical_key") or row.get("canonical") or ""))
        var = _norm_token(str(row.get("variant_key") or row.get("variant") or ""))
        if can and var:
            raw_edges.append((can, var, dedup_safe))

    if dedup_only:
        canonicals_by_var: dict[str, set[str]] = defaultdict(set)
        unsafe_vars: set[str] = set()
        for can, var, dedup_safe in raw_edges:
            canonicals_by_var[var].add(can)
            if not dedup_safe:
                unsafe_vars.add(var)
        entries = [
            ([can], [var])
            for can, var, _ in raw_edges
            if var not in unsafe_vars and len(canonicals_by_var[var]) == 1
        ]
    else:
        entries = [([can], [var]) for can, var, _ in raw_edges]

    return HypocorismTable.from_pairs(entries)


@lru_cache(maxsize=8)
def _load_packaged_table(
    langs: tuple[str, ...],
    dedup_only: bool,
    include_archaic: bool,
) -> HypocorismTable:
    data_file = resources.files("nom_de_broom.data").joinpath("hypocorisms.json")
    rows: list[dict[str, Any]] = json.loads(data_file.read_text(encoding="utf-8"))
    return _load_hypocorisms_rows(
        rows,
        dedup_only=dedup_only,
        include_archaic=include_archaic,
        allowed_langs=set(langs),
    )


def get_hypocorism_table(
    languages: Sequence[str] = ("en", "es"),
    *,
    dedup_only: bool = False,
    include_archaic: bool = False,
) -> HypocorismTable:
    """Load the packaged hypocorism table for the requested language codes.

    Args:
        languages: Language codes to include (supported: ``"en"``, ``"es"``).
        dedup_only: If ``True``, keep only unambiguous ``dedup_safe=true`` rows.
        include_archaic: If ``True``, include rows marked ``is_archaic=true``.

    Returns:
        Cached ``HypocorismTable`` loaded lazily from
        ``nom_de_broom/data/hypocorisms.json``.

    Raises:
        ValueError: If an unsupported language code is requested.
    """
    normalized: list[str] = []
    for lang in languages:
        key = lang.strip().lower()
        if key not in _SUPPORTED_LANGUAGES:
            supported = ", ".join(sorted(_SUPPORTED_LANGUAGES))
            raise ValueError(
                f"Unsupported hypocorism language {lang!r}. Supported: {supported}"
            )
        normalized.append(key)
    return _load_packaged_table(
        tuple(sorted(set(normalized))),
        dedup_only=dedup_only,
        include_archaic=include_archaic,
    )


def load_hypocorisms_csv(
    path: str | Path,
    *,
    dedup_only: bool = False,
    include_archaic: bool = False,
    languages: Sequence[str] | None = None,
) -> HypocorismTable:
    """Load a hypocorism CSV produced by ``scripts/build_hypocorisms.py``.

    Args:
        path: Path to the pipeline-generated CSV.
        dedup_only: If ``True``, keep only rows marked ``dedup_safe=true``.
        include_archaic: If ``True``, include rows marked ``is_archaic=true``
            (useful for historical corpora); defaults to ``False``.
        languages: Optional language filter (e.g. ``("en", "es")``).

    Returns:
        Populated ``HypocorismTable`` matching the selected filters.
    """
    allowed_langs = (
        {lang.strip().lower() for lang in languages} if languages is not None else None
    )
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return _load_hypocorisms_rows(
            csv.DictReader(f),
            dedup_only=dedup_only,
            include_archaic=include_archaic,
            allowed_langs=allowed_langs,
        )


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
    table: HypocorismTable | None = None,
) -> tuple[str, ...]:
    """Return known nicknames for a canonical first name."""
    active = table if table is not None else get_hypocorism_table()
    return active.nicknames_for(first_name)


def canonical_names(
    nickname: str,
    *,
    table: HypocorismTable | None = None,
) -> tuple[str, ...]:
    """Return all canonical first names associated with a nickname."""
    active = table if table is not None else get_hypocorism_table()
    return active.canonicals_for(nickname)


def canonicalize_first_name(
    first_name: str,
    *,
    table: HypocorismTable | None = None,
) -> str:
    """Canonicalize an unambiguous nickname (e.g. ``'Bob'`` -> ``'ROBERT'``)."""
    active = table if table is not None else get_hypocorism_table()
    return active.canonicalize(first_name)

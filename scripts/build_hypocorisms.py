"""Reproducible Kaikki/Wiktionary + empirical-frequency hypocorism pipeline.

Extracts language-tagged given-name diminutives/hypocorisms from Kaikki.org
``pos-name`` JSONL dumps and calibrates each pair against a real-world
first-name frequency table (e.g. voter rolls or SSA/INE vital statistics).

Each edge carries two orthogonal boolean flags instead of a single mutually
exclusive tier:

- ``is_archaic``: tagged archaic/dated/obsolete/historical/rare in Wiktionary
  or below the modern frequency floor (useful to keep for historical corpora
  and exclude for modern corpora).
- ``dedup_safe``: unambiguous (``canonical_count == 1``), single-word
  canonical, alphabetic variant of length >= 3, and low standalone-name ratio.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from nom_de_broom.hygiene import fold_to_ascii, normalize_unicode

LANG_NAMES: Mapping[str, str] = {
    "en": "English",
    "es": "Spanish",
    "de": "German",
    "fr": "French",
    "it": "Italian",
    "pt": "Portuguese",
    "ru": "Russian",
    "pl": "Polish",
}

ARCHAIC_TAGS = frozenset({"archaic", "dated", "obsolete", "historical", "rare"})

_RE_DIM_CLAUSE = re.compile(
    r"(?:diminutive|clipping|short form|pet form|hypocoristic|nickname)"
    r"\s+(?:of|for)\s+(?:the\s+)?"
    r"(?:(?:male|female|unisex|masculine|feminine)\s+)?given names?\s+([^;.(]+)",
    re.IGNORECASE,
)
_RE_CLAUSE_STOP = re.compile(
    r"(?:,\s*(?:equivalent|from|also|used|corresponding|borrowed|often|sometimes|"
    r"usually|especially|chiefly|originally|now|popularized|diminutive)"
    r"|\s+of\s+(?:medieval|modern|recent|ancient|russian|ukrainian|english|spanish)\b"
    r"|\busage\b)",
    re.IGNORECASE,
)
_RE_SPLIT_TARGETS = re.compile(r"\s*(?:,|/|\band\b|\bor\b)\s*", re.IGNORECASE)
_STOP_WORDS = frozenset(
    {"A", "AN", "THE", "VARIOUS", "SEVERAL", "MANY", "CERTAIN", "ANY", "OTHER"}
)

CSV_COLUMNS = (
    "lang",
    "canonical",
    "canonical_key",
    "variant",
    "variant_key",
    "relation",
    "via",
    "gender",
    "tags",
    "canonical_count",
    "standalone_ratio",
    "is_archaic",
    "dedup_safe",
    "source",
)


@dataclass(frozen=True, slots=True)
class RawEdge:
    """Unscored hypocorism edge extracted from Kaikki JSONL."""

    lang: str
    canonical: str
    variant: str
    relation: str
    gender: str
    tags: tuple[str, ...]
    via: str = ""


@dataclass(frozen=True, slots=True)
class ScoredEdge:
    """Empirically gated hypocorism edge ready for CSV export."""

    lang: str
    canonical: str
    canonical_key: str
    variant: str
    variant_key: str
    relation: str
    via: str
    gender: str
    tags: str
    canonical_count: int
    standalone_ratio: float
    is_archaic: bool
    dedup_safe: bool
    source: str

    def to_row(self) -> dict[str, str]:
        """Serialize to CSV row matching ``CSV_COLUMNS``."""
        return {
            "lang": self.lang,
            "canonical": self.canonical,
            "canonical_key": self.canonical_key,
            "variant": self.variant,
            "variant_key": self.variant_key,
            "relation": self.relation,
            "via": self.via,
            "gender": self.gender,
            "tags": self.tags,
            "canonical_count": str(self.canonical_count),
            "standalone_ratio": f"{self.standalone_ratio:.4f}",
            "is_archaic": "true" if self.is_archaic else "false",
            "dedup_safe": "true" if self.dedup_safe else "false",
            "source": self.source,
        }


def _norm_key(value: str) -> str:
    normed = normalize_unicode(value).strip()
    if not normed:
        return ""
    folded = fold_to_ascii(normed).strip().upper()
    return folded if folded else normed.upper()


def _cat_name(cat: object) -> str:
    if isinstance(cat, dict):
        return str(cat.get("name", ""))
    return str(cat)


def _infer_gender(cats: Sequence[str], tags: set[str]) -> str:
    joined = " ".join(cats).lower()
    has_m = bool(re.search(r"\bmale given names\b", joined)) or "masculine" in tags
    has_f = bool(re.search(r"\bfemale given names\b", joined)) or "feminine" in tags
    if "unisex given names" in joined or (has_m and has_f):
        return "U"
    if has_m:
        return "M"
    if has_f:
        return "F"
    return ""


def _parse_targets_from_gloss(gloss: str) -> list[str]:
    match = _RE_DIM_CLAUSE.search(gloss)
    if not match:
        return []
    clause = _RE_CLAUSE_STOP.split(match.group(1), maxsplit=1)[0].strip(" ,;:")
    targets: list[str] = []
    for raw_piece in _RE_SPLIT_TARGETS.split(clause):
        piece = raw_piece.strip(" ,;:\"'")
        if not piece:
            continue
        words = piece.split()
        if len(words) > 4:
            continue
        if not piece[0].isupper():
            continue
        if _norm_key(piece) in _STOP_WORDS:
            continue
        # Reject stray English prose fragments (e.g. "Names beginning with...")
        if any(
            w.lower() in {"beginning", "starting", "ending", "names", "name"}
            for w in words
        ):
            continue
        targets.append(piece)
    return targets


def extract_kaikki_edges(jsonl_path: str | Path, lang: str) -> list[RawEdge]:
    """Extract typed hypocorism edges for ``lang`` from a Kaikki pos-name JSONL."""
    lang_code = lang.strip().lower()
    lang_name = LANG_NAMES.get(lang_code)
    if not lang_name:
        raise ValueError(f"Unsupported language {lang!r}")

    prefix = f"{lang_name.lower()} diminutives of"
    seen: dict[tuple[str, str], RawEdge] = {}

    with Path(jsonl_path).open(encoding="utf-8") as f:
        for line in f:
            if "diminutives of" not in line.lower():
                continue
            rec = json.loads(line)
            variant = normalize_unicode(str(rec.get("word", ""))).strip()
            if not variant or len(variant.split()) > 2:
                continue

            for sense in rec.get("senses", ()):
                cats = [_cat_name(c) for c in sense.get("categories", ())]
                if not any(
                    c.lower().startswith(prefix) and "given names" in c.lower()
                    for c in cats
                ):
                    continue
                gloss = str((sense.get("glosses") or [""])[0])
                raw_tags = {str(t).lower() for t in sense.get("tags", ())}
                gender = _infer_gender(cats, raw_tags)
                kept_tags = tuple(
                    sorted(
                        t
                        for t in raw_tags
                        if t not in {"masculine", "feminine", "neuter", "unisex"}
                    )
                )

                for canonical in _parse_targets_from_gloss(gloss):
                    can_key = _norm_key(canonical)
                    var_key = _norm_key(variant)
                    if not can_key or not var_key or can_key == var_key:
                        continue
                    pair = (can_key, var_key)
                    candidate = RawEdge(
                        lang=lang_code,
                        canonical=canonical,
                        variant=variant,
                        relation="hypocorism",
                        gender=gender,
                        tags=kept_tags,
                    )
                    existing = seen.get(pair)
                    if existing is None or (
                        bool(set(existing.tags) & ARCHAIC_TAGS)
                        and not bool(set(kept_tags) & ARCHAIC_TAGS)
                    ):
                        seen[pair] = candidate

    return _resolve_chains(list(seen.values()))


def _resolve_chains(edges: list[RawEdge]) -> list[RawEdge]:
    """Resolve 1-hop chained diminutives (e.g. Paco -> Paquito via Francisco)."""
    parents_by_var: dict[str, list[RawEdge]] = defaultdict(list)
    for edge in edges:
        parents_by_var[_norm_key(edge.variant)].append(edge)

    resolved: dict[tuple[str, str], RawEdge] = {}
    for edge in edges:
        can_key = _norm_key(edge.canonical)
        var_key = _norm_key(edge.variant)
        grandparents = parents_by_var.get(can_key, [])
        if len(grandparents) == 1 and _norm_key(grandparents[0].canonical) != var_key:
            root = grandparents[0]
            root_key = _norm_key(root.canonical)
            if (root_key, var_key) not in resolved:
                resolved[(root_key, var_key)] = RawEdge(
                    lang=edge.lang,
                    canonical=root.canonical,
                    variant=edge.variant,
                    relation=edge.relation,
                    gender=edge.gender or root.gender,
                    tags=edge.tags,
                    via=edge.canonical,
                )
            continue
        resolved[(can_key, var_key)] = edge

    return list(resolved.values())


def load_frequency_table(path: str | Path) -> dict[str, int]:
    """Load a ``name -> first_count`` frequency mapping from Parquet or CSV."""
    freq_path = Path(path)
    counts: dict[str, int] = defaultdict(int)
    if freq_path.suffix.lower() == ".parquet":
        import pyarrow.parquet as pq  # type: ignore[import-not-found]

        pf = pq.ParquetFile(freq_path)
        schema_names = set(pf.schema_arrow.names)
        if "name" not in schema_names or "first_count" not in schema_names:
            raise ValueError(
                f"Frequency parquet {freq_path} must contain 'name' and "
                f"'first_count' columns; found {sorted(schema_names)}"
            )
        for batch in pf.iter_batches(columns=["name", "first_count"]):
            names_col = batch.column(0).to_pylist()
            counts_col = batch.column(1).to_pylist()
            for raw_name, raw_count in zip(names_col, counts_col, strict=True):
                key = _norm_key(str(raw_name or ""))
                val = int(raw_count or 0)
                if key and val > 0:
                    counts[key] += val
        return dict(counts)

    with freq_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = set(reader.fieldnames or ())
        count_col = (
            "first_count"
            if "first_count" in fieldnames
            else ("count" if "count" in fieldnames else None)
        )
        if "name" not in fieldnames or count_col is None:
            raise ValueError(
                f"Frequency CSV {freq_path} must contain 'name' and "
                f"'first_count' (or 'count') columns; found {sorted(fieldnames)}"
            )
        for row in reader:
            key = _norm_key(row.get("name") or "")
            val = int(row.get(count_col) or 0)
            if key and val > 0:
                counts[key] += val
    return dict(counts)


def load_gender_frequencies(path: str | Path) -> dict[str, tuple[str, float, int]]:
    """Load SSA-style name,sex,count CSV as key -> (majority_sex, share, total)."""
    totals: dict[str, dict[str, int]] = defaultdict(lambda: {"M": 0, "F": 0})
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            key = _norm_key(row.get("name") or "")
            sex = (row.get("sex") or row.get("gender") or "").strip().upper()
            count = int(row.get("count") or 0)
            if key and sex in {"M", "F"} and count > 0:
                totals[key][sex] += count

    out: dict[str, tuple[str, float, int]] = {}
    for key, counts in totals.items():
        total = counts["M"] + counts["F"]
        if total <= 0:
            continue
        if counts["M"] >= counts["F"]:
            out[key] = ("M", counts["M"] / total, total)
        else:
            out[key] = ("F", counts["F"] / total, total)
    return out


def score_and_tier_edges(
    edges: Iterable[RawEdge],
    frequencies: Mapping[str, int],
    *,
    snapshot: str,
    gender_frequencies: Mapping[str, tuple[str, float, int]] | None = None,
    min_canonical_freq: int = 50,
    min_variant_freq: int = 3,
    min_dedup_variant_len: int = 3,
    max_standalone_ratio: float = 0.15,
    minor_canonical_share: float = 0.05,
) -> list[ScoredEdge]:
    """Apply empirical precision gates and assign dedup_safe / search_only / archaic."""
    edge_list = list(edges)
    by_lang_var: dict[tuple[str, str], list[RawEdge]] = defaultdict(list)
    for edge in edge_list:
        by_lang_var[(edge.lang, _norm_key(edge.variant))].append(edge)

    scored: list[ScoredEdge] = []
    source = f"kaikki:{snapshot}"

    for (lang, var_key), group in sorted(by_lang_var.items()):
        var_freq = frequencies.get(var_key, 0)
        non_archaic_freqs: list[tuple[RawEdge, int]] = []

        for edge in group:
            can_key = _norm_key(edge.canonical)
            can_freq = frequencies.get(can_key, 0)
            is_tagged_archaic = bool(set(edge.tags) & ARCHAIC_TAGS)
            # Multi-word canonicals (e.g. "Luis Miguel", "María Teresa") are
            # absent from single-token frequency tables; never mark them
            # archaic solely on a zero count.
            is_low_freq = (
                bool(frequencies)
                and " " not in can_key
                and can_freq < min_canonical_freq
                and var_freq < 5
            )
            if not is_tagged_archaic and not is_low_freq:
                non_archaic_freqs.append((edge, can_freq))

        max_can_freq = max((f for _, f in non_archaic_freqs), default=0)
        # Only prune negligible minor canonicals when the dominant canonical
        # is genuinely high-frequency (e.g. William vs rare Bilal); otherwise
        # keep all non-tagged canonicals in canonical_count so low-frequency
        # regional names (e.g. Abhinav vs Abhishek for Abhi) stay search_only.
        non_tagged_canonicals = {
            _norm_key(e.canonical) for e in group if not (set(e.tags) & ARCHAIC_TAGS)
        }
        all_canonicals = {_norm_key(e.canonical) for e in group}
        if max_can_freq >= 500:
            significant_canonicals = {
                _norm_key(e.canonical)
                for e, f in non_archaic_freqs
                if f >= max_can_freq * minor_canonical_share
            }
        elif non_tagged_canonicals:
            significant_canonicals = non_tagged_canonicals
        else:
            # All senses for this variant are archaic (e.g. Dickon -> Richard):
            # count ambiguity across the archaic canonicals themselves.
            significant_canonicals = all_canonicals
        canonical_count = len(significant_canonicals)

        for edge in sorted(group, key=lambda e: _norm_key(e.canonical)):
            can_key = _norm_key(edge.canonical)
            can_freq = frequencies.get(can_key, 0)
            is_tagged_archaic = bool(set(edge.tags) & ARCHAIC_TAGS)
            is_low_freq = (
                bool(frequencies)
                and " " not in can_key
                and can_freq < min_canonical_freq
                and var_freq < 5
            )
            is_archaic = is_tagged_archaic or is_low_freq

            denom = var_freq + can_freq
            standalone_ratio = (var_freq / denom) if denom > 0 else 0.0

            is_clean_dedup_variant = (
                len(var_key) >= min_dedup_variant_len
                and edge.variant.replace(" ", "").isalpha()
                and (not frequencies or is_archaic or var_freq >= min_variant_freq)
            )
            # Guard against cross-gender traps (e.g. male "Sonny" -> female "Sonia")
            # when an SSA-style gender frequency table is supplied.
            gender_conflict = False
            if gender_frequencies and edge.gender in {"M", "F"}:
                var_g = gender_frequencies.get(var_key)
                if var_g is not None:
                    maj_sex, maj_share, total_g = var_g
                    if total_g >= 20 and maj_share >= 0.80 and maj_sex != edge.gender:
                        gender_conflict = True

            dedup_safe = (
                " " not in can_key
                and is_clean_dedup_variant
                and not gender_conflict
                and canonical_count == 1
                and can_key in significant_canonicals
                and standalone_ratio <= max_standalone_ratio
            )

            scored.append(
                ScoredEdge(
                    lang=lang,
                    canonical=edge.canonical,
                    canonical_key=can_key,
                    variant=edge.variant,
                    variant_key=var_key,
                    relation=edge.relation,
                    via=edge.via,
                    gender=edge.gender,
                    tags=";".join(edge.tags),
                    canonical_count=canonical_count,
                    standalone_ratio=standalone_ratio,
                    is_archaic=is_archaic,
                    dedup_safe=dedup_safe,
                    source=source,
                )
            )

    return scored


def write_hypocorisms_csv(edges: Sequence[ScoredEdge], out_path: str | Path) -> None:
    """Write scored hypocorism edges to the 13-column CSV format."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(CSV_COLUMNS))
        writer.writeheader()
        for edge in edges:
            writer.writerow(edge.to_row())


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for building the hypocorisms CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kaikki",
        action="append",
        required=True,
        help="Input Kaikki JSONL as lang=path (e.g. en=/path/en.jsonl).",
    )
    parser.add_argument(
        "--freq",
        default=None,
        help="Optional first-name frequency table (.parquet or .csv).",
    )
    parser.add_argument(
        "--gender-freq",
        default=None,
        help="Optional SSA-style name,sex,count CSV to block cross-gender traps.",
    )
    parser.add_argument(
        "--snapshot", default="2026-10-31", help="Kaikki snapshot date."
    )
    parser.add_argument("-o", "--out", required=True, help="Output CSV path.")
    args = parser.parse_args(argv)

    raw_edges: list[RawEdge] = []
    for spec in args.kaikki:
        lang, path = spec.split("=", 1)
        raw_edges.extend(extract_kaikki_edges(path, lang))

    frequencies = load_frequency_table(args.freq) if args.freq else {}
    gender_freqs = (
        load_gender_frequencies(args.gender_freq) if args.gender_freq else None
    )
    scored = score_and_tier_edges(
        raw_edges,
        frequencies,
        snapshot=args.snapshot,
        gender_frequencies=gender_freqs,
    )
    write_hypocorisms_csv(scored, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

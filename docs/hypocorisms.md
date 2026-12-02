# Hypocorisms

`nom-de-broom` ships a curated English and Spanish hypocorism table as typed
JSON package data (`nom_de_broom/data/hypocorisms.json`), loaded lazily on first
use and cached in memory.

## Forward, reverse, and safe canonicalization

```python
from nom_de_broom import (
    canonical_names,
    canonicalize_first_name,
    get_hypocorism_table,
    get_nicknames,
)

assert get_nicknames("Francisco") == ("CURRO", "FRAN", "KIKO", "PACO", "PANCHO")
assert canonical_names("Beto") == ("ALBERTO", "HUMBERTO", "NORBERTO", "ROBERTO")

# Unambiguous nicknames map to their canonical form:
assert canonicalize_first_name("Bob") == "ROBERT"
assert canonicalize_first_name("Pepe") == "JOSE"

# Ambiguous nicknames are preserved instead of silently collapsing:
assert canonicalize_first_name("Beto") == "BETO"
assert canonicalize_first_name("Al") == "AL"

# Scope to one language or dedup-safe entries only:
es_table = get_hypocorism_table(("es",), dedup_only=True)
```

## Orthogonal flags: `is_archaic` and `dedup_safe`

Every row in the CSV schema carries two independent boolean flags:

- **`is_archaic`**: whether the nickname is historical/rare in modern records
  (excluded by default; pass `include_archaic=True` for historical corpora).
- **`dedup_safe`**: whether the nickname maps unambiguously to a single
  canonical name (pass `dedup_only=True` when collapsing records).

## Building larger tables from Kaikki / Wiktionary

For broader recall, `scripts/build_hypocorisms.py` (available in the source
repository checkout, not bundled in the wheel) builds a filtered CSV from
Kaikki.org Wiktionary dumps gated by real first-name frequency and an optional
SSA gender-consistency check (`--gender-freq`), and loads directly via
`load_hypocorisms_csv()`.

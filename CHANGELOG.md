# Changelog

All notable changes to Nom de Broom are documented in this file.

## [0.3.0] - 2026-12-01

### First PyPI release

- Renamed `clean-names` to Nom de Broom. The command and distribution are
  `nom-de-broom`. Import the same functions from `nom_de_broom`.

- Extract explicitly labeled relatives from personal names. The Python records
  expose `relation` and `relative`. The CSV writer adds `Relation` and
  `Relative` and preserves namesakes with different named relatives.

### Added

- **Pre-parse hygiene (`clean_names.hygiene`):** Unicode NFKC normalization, curly quote/dash cleanup, control and zero-width character stripping, ASCII diacritic folding (`fold_to_ascii`), placeholder detection (`N/A`, `UNKNOWN`, `(none)`), parenthetical/bracketed annotation and quoted nickname extraction without corrupting apostrophes (`O'Brien, D'Angelo`), stray apostrophe spacing repair (`D' Oyen` -> `D'Oyen`), and shared-surname propagation on joint names (`Smith, John & Jane`).
- **U.S. Census & hybrid surname normalization:** `census_normalize()` (Word et al. 2007 / Comenetz 2016) and particle-aware `split_hybrid_surname()` (`Kennedy-Wall`, `Caraballo Santiago`, `De La Cruz`, `DE MELLO E SILVA`).
- **Pluggable parser backends (`clean_names.parsers`):**
  - `NameparserBackend` (default, built on `nameparser>=3.0`, with fixes for `LAST, (none)`, `SMITH, JR., JOHN`, and title-like surnames before commas).
  - `ParsernaamBackend` (optional `[ml]` extra wrapping `appeler/parsernaam` with `ml_threshold` fallback).
  - `LLMParserBackend` (optional `[llm]` extra) shipping `NAME_PARSE_SYSTEM_PROMPT` and strict `NAME_PARSE_JSON_SCHEMA` with `from_museclient()` and `from_batchlane()` adapters.
  - `CascadeBackend` and `is_ambiguous()` to escalate only hard/ambiguous rows (missing surnames, non-Latin scripts, uncomma'd 3+ token names).
- **Shared hypocorisms (`clean_names.hypocorisms`):** Bidirectional `HypocorismTable` backed by packaged `clean_names/data/hypocorisms.json`, `get_hypocorism_table()`, `load_hypocorism_table()`, `load_hypocorisms_csv()`, `get_nicknames()`, `canonical_names()`, `canonicalize_first_name()`, and opt-in `canonicalize_nicknames=True` in `clean_csv()` / `iter_clean_csv()`.
- **Batch API, streaming CSV & modern CLI:** `clean_names()`, `clean_csv()`, `iter_clean_csv()`, and `clean-names` `argparse` entry point (`--parser`, `--no-split-joint`, `-o`, `-c`, `-a`, `-V`).

### Changed

- Migrated packaging from `setup.py` / `setup.cfg` / `requirements.txt` to `uv` (`pyproject.toml`, `uv_build`, `uv.lock`, `src/clean_names/` layout) targeting Python 3.13+.
- Replaced Travis CI and AppVeyor with GitHub Actions CI (`ruff`, `pyright`, `pytest`, `uv build`) and trusted-publishing release workflow.

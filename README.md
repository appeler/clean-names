# Nom de Broom

[![CI](https://github.com/appeler/nom-de-broom/actions/workflows/ci.yml/badge.svg)](https://github.com/appeler/nom-de-broom/actions/workflows/ci.yml)
[![Docs](https://github.com/appeler/nom-de-broom/actions/workflows/docs.yml/badge.svg)](https://github.com/appeler/nom-de-broom/actions/workflows/docs.yml)
[![PyPI downloads](https://img.shields.io/pepy/dt/nom-de-broom)](https://pypi.org/project/nom-de-broom/)

Clean, normalize, parse, and deduplicate lists of dirty human names in CSV files or Python.

`nom-de-broom` separates name processing into three composable stages:

1. **Pre-parse hygiene** (`normalize_raw_name`, `census_normalize`, `split_hybrid_surname`, `is_organization`): Unicode NFKC normalization, curly quote/dash cleanup, placeholder detection (`N/A`, `<UNKNOWN>`, `DO NOT USE`, `(none)`), structural non-person flagging (`LLC`, `PAC`, `Friends of ...`, `Estate of ...`), parenthetical annotation & quoted nickname extraction (without corrupting apostrophes like `O'Brien, D'Angelo`), joint-name splitting with shared-surname propagation (`Smith, John A. & Jane B.`, while keeping `Mr. & Mrs. John Smith` intact), U.S. Census surname-table normalization (Word et al. 2007 / Comenetz 2016), and particle-aware hybrid surname splitting (`Kennedy-Wall`, `Caraballo Santiago`, `De La Cruz`).
2. **Pluggable parsing** (`NameparserBackend`, `ParsernaamBackend`, `LLMParserBackend`, `CascadeBackend`): deterministic `nameparser>=3.0` by default, optional ML via [appeler/parsernaam](https://github.com/appeler/parsernaam), optional structured LLM parsing via [gojiplus/museclient](https://github.com/gojiplus/museclient) or [gojiplus/batchlane](https://github.com/gojiplus/batchlane), and `CascadeBackend` to escalate only ambiguous rows (such as uncomma'd multi-word Hispanic surnames).
3. **Deterministic deduplication, hypocorisms & streaming CSV I/O** (`clean_csv`, `iter_clean_csv`, `nom-de-broom` CLI, `get_hypocorism_table`, `canonicalize_first_name`, `get_nicknames`, `load_hypocorisms_csv`).

## Mental map: how to clean dirty name data

Before running a parser, walk through five questions about your column:

1. **Are all rows actually people?** Administrative and donor files (FEC, DIME, lobbying) mix people with placeholders (`<UNKNOWN>`, `(none)`, `DO NOT USE`) and organizations (`ACME HOLDINGS LLC`, `FRIENDS OF JANE DOE`, `ESTATE OF JOHN DOE`). `nom-de-broom` skips placeholders automatically and sets `is_organization=True` on unambiguous legal/committee/estate markers (non-destructively, so you decide whether to filter them). Ambiguous entity disambiguation (`Apple` vs. `Apple Martin`) is an NER task outside this package.
2. **What irrelevant info is embedded in the string?** Parenthetical tags `(D-CA)`, `[Deceased]`, and quoted nicknames `"Johnny"` are extracted into `annotations` and `nickname` before parsing—never silently merged into `first` or `last` and never corrupting apostrophes (`O'Brien, D'Angelo`, `D' Oyen`).
3. **How is name order encoded?**
   - **Comma-formatted (`LAST, FIRST`)**: deterministic `NameparserBackend` handles ~99.98% of US voter records at ~15k rows/s.
   - **Uncomma'd 2-token mixed-order (`Kim Yeon`, `Nichols Richard`)**: use `ParsernaamBackend` (or `CascadeBackend` with `should_escalate=lambda h, r: is_ambiguous(h, r, escalate_two_token_uncomma=True)`).
   - **Uncomma'd 3+ token compound surnames (`Angelica Caraballo Santiago`)**: use `CascadeBackend(escalator=LLMParserBackend.from_museclient(...))`—only the ~4% ambiguous rows escalate, and identical strings are deduplicated so you never pay twice.
4. **What downstream key do you need?**
   - **U.S. Census / WRU lookup**: use `census_last` (`DELACRUZ`, `GARCIALOPEZ`) and fall back to `surname_parts` (`('GARCIA', 'LOPEZ')`, `('CARABALLO', 'SANTIAGO')`).
   - **Deduplication vs. corpus search**: `canonicalize_first_name` only collapses unambiguous nicknames (`Bob → ROBERT`, `Pepe → JOSE`) and leaves ambiguous ones (`Al`, `Pat`, `Beto`) untouched. For full multilingual Kaikki/Wiktionary coverage with orthogonal `is_archaic` and `dedup_safe` flags, build and load via `scripts/build_hypocorisms.py` + `load_hypocorisms_csv()`.
5. **How big is the file?** `clean_names()` deduplicates unique inputs before calling any parser backend, and `iter_clean_csv(..., chunk_size=10_000)` streams multi-million-row CSVs in bounded memory.

## Related packages

- [appeler/parsernaam](https://github.com/appeler/parsernaam) — character-level LSTM for `first_last` vs. `last_first` order detection (optional `[ml]` backend).
- [appeler/search-names](https://github.com/appeler/search-names) — corpus search, pattern expansion, and alias/title augmentation.
- [gojiplus/batchlane](https://github.com/gojiplus/batchlane) & [gojiplus/museclient](https://github.com/gojiplus/museclient) — metered, cached LLM batch transport for `LLMParserBackend`.

## Installation

```bash
pip install nom-de-broom
```

Optional extras:

```bash
pip install "nom-de-broom[ml]"   # parsernaam ML backend
pip install "nom-de-broom[llm]"  # batchlane async LLM batching
# For budget-capped cached Muse Spark calls:
uv add "museclient @ git+https://github.com/gojiplus/museclient"
```

## Usage

### Command line

```bash
nom-de-broom names.csv -o cleaned_names.csv
```

Options:

```text
  -h, --help            show this help message and exit
  -o, --out OUTFILE     Output CSV file path (default: cleaned_names.csv)
  -c, --column COLUMN   Column name in the CSV containing names (default: Name)
  -a, --all             Export all names without deduplicating
  -p, --parser {nameparser,parsernaam}
                        Parser backend to use (default: nameparser)
  --no-split-joint      Keep joint names containing '&' or '/' as a single record
  -V, --version         Show program version and exit
```

### Python API

```python
from nom_de_broom import (
    canonicalize_first_name,
    clean_csv,
    clean_name,
    clean_names,
    get_nicknames,
)

# Deterministic parsing + Census/hybrid surname fields
cleaned = clean_name("García-López, María")
assert cleaned[0].census_last == "GARCIALOPEZ"
assert cleaned[0].surname_parts == ("GARCIA", "LOPEZ")

# Shared hypocorism lookup (English + Spanish, forward and reverse)
assert canonicalize_first_name("Bob") == "ROBERT"
assert canonicalize_first_name("Pepe") == "JOSE"
assert get_nicknames("Francisco") == ("CURRO", "FRAN", "KIKO", "PACO", "PANCHO")

# Batch parsing and streaming CSV workflow
grouped = clean_names(["HALL, GUS", "BROWN, EDMUND G JR"])
written = clean_csv("names.csv", "cleaned_names.csv", col="Name")
```

For hard/ambiguous rows (such as uncomma'd multi-word surnames), escalate only ambiguous inputs via `CascadeBackend`:

```python
from nom_de_broom import CascadeBackend, LLMParserBackend, clean_names

llm = LLMParserBackend.from_batchlane("groq/llama-3.3-70b-versatile")
cascade = CascadeBackend(escalator=llm)
results = clean_names(["HALL, GUS", "Angelica Caraballo Santiago"], parser=cascade)
print(cascade.last_batch_stats)
```

### Names with a labeled relative

`clean_name("Kanhiya Lal S/o Goutam Lal")` returns one person with first name
`Kanhiya`, last name `Lal`, relation `son of`, and relative `Goutam Lal`.
CSV output includes `Relation` and `Relative`. Two people named Manoj Kumar
with different named fathers retain separate rows. See the
[cleaning guide](https://github.com/appeler/nom-de-broom/blob/master/docs/guide.md#labeled-relatives) for accepted labels.

## Application

Originally built to clean candidate names in CF-Scores from the [Database on Ideology, Money in Politics, and Elections (DIME)](http://data.stanford.edu/dime). The processed dataset is archived on [Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/28949).

<!-- adjacent:start -->

## 🔗 Adjacent Repositories

- [appeler/parsernaam](https://github.com/appeler/parsernaam) — AI name parsing. Predict first or last name using a DL model.
- [appeler/search-names](https://github.com/appeler/search-names) — Search a long list of names \(patterns\) in a large text corpus systematically and quickly

_Powered by [Adjacent](https://github.com/gojiplus/adjacent)_

<!-- adjacent:end -->

## License

MIT License. See [LICENSE](https://github.com/appeler/nom-de-broom/blob/master/LICENSE).

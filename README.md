# clean-names

[![PyPI](https://img.shields.io/pypi/v/clean-names)](https://pypi.org/project/clean-names/)
[![CI](https://github.com/appeler/clean-names/actions/workflows/ci.yml/badge.svg)](https://github.com/appeler/clean-names/actions/workflows/ci.yml)
[![Python](https://img.shields.io/pypi/pyversions/clean-names)](https://pypi.org/project/clean-names/)
[![Downloads](https://static.pepy.tech/badge/clean-names)](https://pepy.tech/projects/clean-names)

Clean, normalize, parse, and deduplicate lists of dirty human names in CSV files or Python.

`clean-names` separates name processing into three composable stages:

1. **Pre-parse hygiene** (`normalize_raw_name`, `census_normalize`, `split_hybrid_surname`): Unicode NFKC normalization, curly quote/dash cleanup, placeholder detection (`N/A`, `UNKNOWN`, `(none)`), parenthetical annotation & quoted nickname extraction (without corrupting apostrophes like `O'Brien, D'Angelo`), joint-name splitting with shared-surname propagation (`Smith, John & Jane`), U.S. Census surname-table normalization (Word et al. 2007 / Comenetz 2016), and particle-aware hybrid surname splitting (`Kennedy-Wall`, `Caraballo Santiago`, `De La Cruz`).
2. **Pluggable parsing** (`NameparserBackend`, `ParsernaamBackend`, `LLMParserBackend`, `CascadeBackend`): deterministic `nameparser>=3.0` by default, optional ML via [appeler/parsernaam](https://github.com/appeler/parsernaam), optional structured LLM parsing via [gojiplus/museclient](https://github.com/gojiplus/museclient) or [gojiplus/batchlane](https://github.com/gojiplus/batchlane), and `CascadeBackend` to escalate only ambiguous rows (such as uncomma'd multi-word Hispanic surnames).
3. **Deterministic deduplication, hypocorisms & CSV I/O** (`process_name_list`, `clean-names` CLI, `canonicalize_first_name`, `get_nicknames`).

## Related packages

- [appeler/parsernaam](https://github.com/appeler/parsernaam) — character-level LSTM for `first_last` vs. `last_first` order detection (optional `[ml]` backend).
- [appeler/search-names](https://github.com/appeler/search-names) — corpus search, pattern expansion, and alias/title augmentation.
- [gojiplus/batchlane](https://github.com/gojiplus/batchlane) & [gojiplus/museclient](https://github.com/gojiplus/museclient) — metered, cached LLM batch transport for `LLMParserBackend`.

## Installation

```bash
pip install clean-names
```

Optional extras:

```bash
pip install "clean-names[ml]"   # parsernaam ML backend
pip install "clean-names[llm]"  # batchlane async LLM batching
# For budget-capped cached Muse Spark calls:
uv add "museclient @ git+https://github.com/gojiplus/museclient"
```

## Usage

### Command line

```bash
clean-names sample_input.csv -o sample_output.csv
```

Options:

```text
  -h, --help            show this help message and exit
  -o, --out OUTFILE     Output CSV file path (default: sample_output.csv)
  -c, --column COLUMN   Column name in the CSV containing names (default: Name)
  -a, --all             Export all names without deduplicating
  -p, --parser {nameparser,parsernaam}
                        Parser backend to use (default: nameparser)
  --no-split-joint      Keep joint names containing '&' or '/' as a single record
  -V, --version         Show program version and exit
```

### Python API

```python
from clean_names import (
    canonicalize_first_name,
    clean_name,
    clean_names,
    get_nicknames,
    process_name_list,
)

# Deterministic parsing + Census/hybrid surname fields
cleaned = clean_name("García-López, María")
assert cleaned[0].census_last == "GARCIALOPEZ"
assert cleaned[0].surname_parts == ("GARCIA", "LOPEZ")

# Shared hypocorism lookup (English + Spanish, forward and reverse)
assert canonicalize_first_name("Bob") == "ROBERT"
assert canonicalize_first_name("Pepe") == "JOSE"
assert get_nicknames("Francisco") == ("CURRO", "FRAN", "KIKO", "PACO", "PANCHO")

# Batch parsing and CSV workflow
grouped = clean_names(["HALL, GUS", "BROWN, EDMUND G JR"])
rows = process_name_list("sample_input.csv", outfile="out.csv", col="Name")
```

For hard/ambiguous rows (such as uncomma'd multi-word surnames), escalate only ambiguous inputs via `CascadeBackend`:

```python
from clean_names import CascadeBackend, LLMParserBackend, clean_names

llm = LLMParserBackend.from_batchlane("groq/llama-3.3-70b-versatile")
cascade = CascadeBackend(escalator=llm)
results = clean_names(["HALL, GUS", "Angelica Caraballo Santiago"], parser=cascade)
print(cascade.last_batch_stats)
```

## Application

Originally built to clean candidate names in CF-Scores from the [Database on Ideology, Money in Politics, and Elections (DIME)](http://data.stanford.edu/dime). The processed dataset is archived on [Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/28949).

## License

MIT License. See [LICENSE](LICENSE).

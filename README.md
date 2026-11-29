# clean-names

[![CI](https://github.com/appeler/clean-names/actions/workflows/ci.yml/badge.svg)](https://github.com/appeler/clean-names/actions/workflows/ci.yml)

Clean, parse, and deduplicate lists of dirty human names in CSV files or Python.

Given a CSV with a column containing inconsistently formatted names (`"LAST, FIRST"`, `"FIRST LAST"`, `"LAST, FIRST MIDDLE, JR."`, etc. — see [sample_input.csv](sample_input.csv)), `clean-names` preserves all input columns and appends `uniqid`, `FirstName`, `MiddleInitial/Name`, `LastName`, `RomanNumeral`, `Title`, and `Suffix` (see [sample_output.csv](sample_output.csv)). Duplicate names are removed by default.

## Application

Originally built to clean candidate names in CF-Scores from the [Database on Ideology, Money in Politics, and Elections (DIME)](http://data.stanford.edu/dime). The processed dataset is archived on [Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/28949).

## Installation

```bash
uv pip install .
```

Or for development:

```bash
git clone https://github.com/appeler/clean-names.git
cd clean-names
uv sync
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
  -V, --version         Show program version and exit
```

### Python API

```python
from clean_names import clean_name, process_name_list

cleaned = clean_name("SHRIVER, ROBERT SARGENT, JR.")
rows = process_name_list("sample_input.csv", outfile="out.csv", col="Name")
```

## License

MIT License. See [LICENSE](LICENSE).

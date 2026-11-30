# CLI & streaming CSV

Large donor tables and voter rolls (1M–10M+ rows) should never be buffered
entirely in memory. Both the `clean-names` CLI and the Python CSV helpers
stream input in bounded chunks (`chunk_size=10_000` by default).

## Command line

```bash
clean-names names.csv -o cleaned_names.csv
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

## Python streaming API

- **`clean_csv(infile, outfile, ...)`** streams `infile` directly to `outfile`
  in chunks of `chunk_size` rows and returns the number of rows written (`int`).
  Pass `include_all=True` (`--all`) for strictly `O(chunk_size)` memory;
  default deduplication retains `O(unique keys)` seen tuples in memory.
- **`iter_clean_csv(infile, ...)`** yields cleaned row dictionaries lazily one
  at a time for custom downstream pipelines.

```python
from clean_names import clean_csv, iter_clean_csv

rows_written = clean_csv(
    "voters.csv",
    "voters_cleaned.csv",
    col="Name",
    canonicalize_nicknames=True,
    chunk_size=10_000,
)

for row in iter_clean_csv("voters.csv", col="Name"):
    ...
```

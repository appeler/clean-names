# CLI & streaming CSV

Large donor tables and voter rolls (1M–10M+ rows) should never be buffered
entirely in memory. Both the `nom-de-broom` CLI and the Python CSV helpers
stream input in bounded chunks (`chunk_size=10_000` by default).

## Command line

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

## Python streaming API

- **`clean_csv(infile, outfile, ...)`** streams `infile` directly to `outfile`
  in chunks of `chunk_size` rows and returns the number of rows written (`int`).
  Pass `include_all=True` (`--all`) for strictly `O(chunk_size)` memory;
  default deduplication retains `O(unique keys)` seen tuples in memory.
- **`iter_clean_csv(infile, ...)`** yields cleaned row dictionaries lazily one
  at a time for custom downstream pipelines.

```python
from nom_de_broom import clean_csv, iter_clean_csv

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

## Relatives in CSV output

Two columns, `Relation` and `Relative`, accompany the parsed name. Given these
two records, the default CSV cleaner writes both:

| Name | FirstName | LastName | Relation | Relative |
| --- | --- | --- | --- | --- |
| Manoj Kumar S/o Swai Singh | MANOJ | Kumar | son of | Swai Singh |
| Manoj Kumar S/o Keshar Dev | MANOJ | Kumar | son of | Keshar Dev |

Deduplication includes the relationship and the relative's name, ignoring case
and repeated spaces. An unlabeled record stays distinct from a labeled record.
Use `--all` to retain repeated input records as well.
If a source already has a `Relation` or `Relative` column, its values are
preserved. The corresponding generated column gains a `Parsed` prefix until
its heading is unique, for example `ParsedRelative`.

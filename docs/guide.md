# Cleaning dirty names

Real-world name columns (voter files, FEC/DIME donor tables, campaign filings,
corporate registries) mix personal names with organizations, placeholders,
annotations, diacritics, and joint household entries.

`nom-de-broom` separates cleaning into five explicit stages so you can inspect
and control each one:

1. **Is this a person at all?**
   Use `is_placeholder()` and `is_organization()` (or inspect
   `HygieneResult.is_organization`) before parsing. Records like
   `"ACME HOLDINGS LLC"`, `"FRIENDS OF JANE DOE"`, `"ESTATE OF JOHN DOE"`, or
   `"<UNKNOWN>"` are flagged rather than silently parsed as people.
2. **Strip non-name noise without losing signal.**
   `normalize_raw_name()` applies Unicode NFKC normalization, deletes zero-width
   characters, extracts parenthetical annotations (party/state tags, maiden
   names) into `annotations`, and extracts quoted nicknames into `nicknames`.
3. **Split joint records.**
   Entries such as `"Smith, John A. & Jane B."` expand into separate person
   records with surname propagation unless `split_joint=False`, while household
   honorific prefixes like `"Mr. & Mrs. John Smith"` and organizations like
   `"Smith & Sons LLC"` are kept intact as a single record.
4. **Parse into structured parts.**
   `clean_name()` and `clean_names()` produce `CleanedName` records containing
   `first`, `middle`, `last`, `title`, `suffix`, and `roman_numeral`.
5. **Normalize for downstream linkage.**
   Every `CleanedName` includes:
   - `census_last`: U.S. Census-style surname key (ASCII-folded, punctuation
     stripped, uppercase, e.g. `"García-López"` → `"GARCIALOPEZ"`).
   - `surname_parts`: split components for compound/hyphenated surnames
     (`("GARCIA", "LOPEZ")`) for hybrid BISG and record-linkage workflows.

## Example

```python
from nom_de_broom import clean_name, is_organization, normalize_raw_name

assert is_organization("FRIENDS OF JANE DOE")
assert is_organization("ACME HOLDINGS LLC")

hygiene = normalize_raw_name("Smith, John A. & Jane B. (D/CA)")
assert len(hygiene) == 2

records = clean_name("García-López, María")
assert records[0].census_last == "GARCIALOPEZ"
assert records[0].surname_parts == ("GARCIA", "LOPEZ")
```

## Labeled relatives

Electoral records sometimes print a parent's or spouse's name alongside the
candidate's. The cleaner recognizes the slash in a relationship label before
it splits a joint entry into people. For example:

```python
from nom_de_broom import clean_name

(person,) = clean_name("Kanhiya Lal S/o Goutam Lal")
assert (person.first, person.last) == ("Kanhiya", "Lal")
assert (person.relation, person.relative) == ("son of", "Goutam Lal")
```

The supported labels are `S/O`, `D/O`, `W/O`, the English phrases
`son of`, `daughter of`, `wife of`, and the Hindi labels `पुत्र`, `पुत्री`,
and `पत्नी`. Uppercase and lowercase Latin letters, a zero for the O,
and parenthesized or bracketed labels are accepted. The relative's name
retains its spelling, including any quoted nickname in the relative's name. Both fields are empty strings on an unlabeled row.

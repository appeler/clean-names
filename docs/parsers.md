# Parsers & escalation

`clean-names` supports pluggable parser backends behind the `ParserBackend`
protocol so you can stay fast and deterministic on easy rows while escalating
only genuinely ambiguous inputs.

## Available backends

- **`NameparserBackend` (default):** Pure-Python rule parser built on
  `nameparser`. Fast (~50k–100k unique names/sec), zero model downloads, and
  configurable suffix standardization (`standardize_suffix=True` by default).
- **`ParsernaamBackend` (`clean-names[ml]`):** Optional ML ordering model via
  `parsernaam` that predicts whether an uncomma'd string is `first_last` or
  `last_first` and falls back to `NameparserBackend` below `ml_threshold`.
- **`LLMParserBackend` (`clean-names[llm]`):** Structured JSON extraction via
  `gojiplus/batchlane` (`LLMParserBackend.from_batchlane(...)`) or
  `gojiplus/museclient` (`LLMParserBackend.from_museclient(...)`). Falls back
  to `NameparserBackend` if a row returns an empty or malformed response.
- **`CascadeBackend`:** Runs `NameparserBackend` first and escalates only rows
  flagged by `is_ambiguous()` (uncomma'd 3+ token names, non-Latin scripts,
  or—when `escalate_two_token_uncomma=True`—uncomma'd 2-token names where
  `last_first` inversion is possible).

## Deduplication before parsing

`clean_names()` deduplicates identical normalized strings before calling
`backend.parse_batch()`. On repeated administrative files (multi-year voter
rolls or FEC donor tables), each unique string is parsed—and billed on LLM
backends—only once per batch.

## Example

```python
from clean_names import CascadeBackend, LLMParserBackend, clean_names

llm = LLMParserBackend.from_batchlane("groq/llama-3.3-70b-versatile")
cascade = CascadeBackend(escalator=llm)

results = clean_names(
    ["HALL, GUS", "Angelica Caraballo Santiago"],
    parser=cascade,
)
print(cascade.last_batch_stats)
```

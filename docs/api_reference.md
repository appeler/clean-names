# API reference

## Core functions

```{eval-rst}
.. autofunction:: clean_names.clean_name
.. autofunction:: clean_names.clean_names
.. autofunction:: clean_names.iter_clean_csv
.. autofunction:: clean_names.process_name_list
.. autoclass:: clean_names.CleanedName
   :members:
```

## Pre-parse hygiene & Census / hybrid surnames

```{eval-rst}
.. autoclass:: clean_names.HygieneResult
   :members:
.. autofunction:: clean_names.normalize_raw_name
.. autofunction:: clean_names.normalize_unicode
.. autofunction:: clean_names.fold_to_ascii
.. autofunction:: clean_names.is_placeholder
.. autofunction:: clean_names.is_organization
.. autofunction:: clean_names.census_normalize
.. autofunction:: clean_names.split_hybrid_surname
```

## Parser backends

```{eval-rst}
.. autoclass:: clean_names.NameparserBackend
   :members:
.. autoclass:: clean_names.ParsernaamBackend
   :members:
.. autoclass:: clean_names.LLMParserBackend
   :members:
.. autoclass:: clean_names.CascadeBackend
   :members:
.. autofunction:: clean_names.is_ambiguous
.. autofunction:: clean_names.resolve_parser
```

## Shared hypocorisms

```{eval-rst}
.. autoclass:: clean_names.HypocorismTable
   :members:
.. autofunction:: clean_names.get_hypocorism_table
.. autofunction:: clean_names.load_hypocorism_table
.. autofunction:: clean_names.load_hypocorisms_csv
.. autofunction:: clean_names.canonicalize_first_name
.. autofunction:: clean_names.canonical_names
.. autofunction:: clean_names.get_nicknames
```

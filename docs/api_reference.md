# API reference

## Core functions

```{eval-rst}
.. autofunction:: nom_de_broom.clean_name
.. autofunction:: nom_de_broom.clean_names
.. autofunction:: nom_de_broom.clean_csv
.. autofunction:: nom_de_broom.iter_clean_csv
.. autoclass:: nom_de_broom.CleanedName
   :members:
```

## Pre-parse hygiene & Census / hybrid surnames

```{eval-rst}
.. autoclass:: nom_de_broom.HygieneResult
   :members:
.. autofunction:: nom_de_broom.normalize_raw_name
.. autofunction:: nom_de_broom.normalize_unicode
.. autofunction:: nom_de_broom.fold_to_ascii
.. autofunction:: nom_de_broom.is_placeholder
.. autofunction:: nom_de_broom.is_organization
.. autofunction:: nom_de_broom.census_normalize
.. autofunction:: nom_de_broom.split_hybrid_surname
```

## Parser backends

```{eval-rst}
.. autoclass:: nom_de_broom.NameparserBackend
   :members:
.. autoclass:: nom_de_broom.ParsernaamBackend
   :members:
.. autoclass:: nom_de_broom.LLMParserBackend
   :members:
.. autoclass:: nom_de_broom.CascadeBackend
   :members:
.. autofunction:: nom_de_broom.is_ambiguous
.. autofunction:: nom_de_broom.resolve_parser
```

## Shared hypocorisms

```{eval-rst}
.. autoclass:: nom_de_broom.HypocorismTable
   :members:
.. autofunction:: nom_de_broom.get_hypocorism_table
.. autofunction:: nom_de_broom.load_hypocorism_table
.. autofunction:: nom_de_broom.load_hypocorisms_csv
.. autofunction:: nom_de_broom.canonicalize_first_name
.. autofunction:: nom_de_broom.canonical_names
.. autofunction:: nom_de_broom.get_nicknames
```

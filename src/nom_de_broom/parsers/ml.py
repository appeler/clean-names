"""Optional ML parser backend wrapping appeler/parsernaam."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from math import isfinite
from typing import Any

from nom_de_broom.hygiene import HygieneResult
from nom_de_broom.models import CleanedName
from nom_de_broom.parsers.base import ParserBackend, build_cleaned_name
from nom_de_broom.parsers.rule import NameparserBackend


def _load_parsernaam() -> tuple[Any, Callable[..., Any]]:
    try:
        import pandas as pd  # type: ignore[import-not-found]
        from parsernaam import parse_names  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(
            "ParsernaamBackend requires the optional ML dependencies. "
            "Install them with: uv add 'nom-de-broom[ml]' or pip install parsernaam"
        ) from exc
    return pd, parse_names


class ParsernaamBackend:
    """ML parser backend using appeler/parsernaam with rule-based fallback.

    Predictions with ``score < ml_threshold`` or label ``unknown`` fall back to
    ``fallback`` (defaults to :class:`NameparserBackend`) with
    ``model_score=None``.
    """

    name = "parsernaam"

    def __init__(
        self,
        *,
        ml_threshold: float = 0.8,
        fallback: ParserBackend | None = None,
        parse_fn: Callable[[Sequence[str]], Sequence[Mapping[str, Any]]] | None = None,
    ) -> None:
        if not 0.0 <= ml_threshold <= 1.0:
            raise ValueError("ml_threshold must be between 0.0 and 1.0")
        self.ml_threshold = ml_threshold
        self.fallback: ParserBackend = fallback or NameparserBackend()
        self._parse_fn = parse_fn

    def _run_model(self, names: Sequence[str]) -> list[Mapping[str, Any]]:
        if self._parse_fn is not None:
            return list(self._parse_fn(names))
        pd, parse_names = _load_parsernaam()
        df = pd.DataFrame({"name": list(names)})
        result_df = parse_names(df, names_col="name")
        return list(result_df["parsed_name"])

    def _from_prediction(
        self,
        hygiene: HygieneResult,
        pred: Mapping[str, Any],
    ) -> CleanedName:
        if hygiene.last_only or "," in hygiene.cleaned:
            return self.fallback.parse_one(hygiene)

        label = str(pred.get("type") or pred.get("label") or "unknown").lower()
        raw_score = pred.get("prob") if "prob" in pred else pred.get("score")
        score = (
            float(raw_score)
            if isinstance(raw_score, int | float) and isfinite(float(raw_score))
            else None
        )

        if score is None or score < self.ml_threshold or label == "unknown":
            return self.fallback.parse_one(hygiene)

        tokens = hygiene.cleaned.split()
        if not tokens:
            return self.fallback.parse_one(hygiene)

        if label == "first":
            if len(tokens) == 1:
                return build_cleaned_name(
                    first=tokens[0],
                    middle="",
                    last="",
                    hygiene=hygiene,
                    parser_used=self.name,
                    model_score=score,
                )
            return self.fallback.parse_one(hygiene)
        if label == "last":
            return build_cleaned_name(
                first="",
                middle="",
                last=" ".join(tokens),
                hygiene=hygiene,
                parser_used=self.name,
                model_score=score,
            )
        if label == "first_last" and len(tokens) >= 2:
            parsed = self.fallback.parse_one(hygiene)
            return replace(parsed, parser_used=self.name, model_score=score)
        if label == "last_first" and len(tokens) >= 2:
            reordered = replace(hygiene, cleaned=f"{tokens[0]}, {' '.join(tokens[1:])}")
            parsed = self.fallback.parse_one(reordered)
            return replace(parsed, parser_used=self.name, model_score=score)
        return self.fallback.parse_one(hygiene)

    def parse_one(self, hygiene: HygieneResult) -> CleanedName:
        """Parse a single normalized name using parsernaam with fallback."""
        return self.parse_batch([hygiene])[0]

    def parse_batch(self, items: Sequence[HygieneResult]) -> list[CleanedName]:
        """Parse a batch of normalized names using parsernaam with fallback."""
        if not items:
            return []
        predictions = self._run_model([item.cleaned for item in items])
        if len(predictions) != len(items):
            raise ValueError(
                f"parsernaam returned {len(predictions)} rows for {len(items)} inputs"
            )
        return [
            self._from_prediction(item, pred)
            for item, pred in zip(items, predictions, strict=True)
        ]

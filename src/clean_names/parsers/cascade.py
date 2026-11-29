"""Cascade parser backend that escalates only ambiguous rows."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from clean_names.hygiene import HygieneResult
from clean_names.models import CleanedName
from clean_names.parsers.base import ParserBackend
from clean_names.parsers.rule import NameparserBackend


@dataclass(frozen=True, slots=True)
class CascadeStats:
    """Telemetry for the most recent CascadeBackend batch."""

    total: int
    escalated: int

    @property
    def escalation_rate(self) -> float:
        """Fraction of inputs escalated to the secondary parser."""
        return self.escalated / self.total if self.total else 0.0


def _has_non_latin_letters(text: str) -> bool:
    return any(ch.isalpha() and "LATIN" not in unicodedata.name(ch, "") for ch in text)


def is_ambiguous(
    hygiene: HygieneResult,
    parsed: CleanedName,
    *,
    escalate_two_token_uncomma: bool = False,
) -> bool:
    """Return True when a deterministic parse should escalate to ML or an LLM.

    Flags high-value failure modes while leaving standard rows at $0:

    1. Missing surname on a non-``last_only`` person input.
    2. Uncomma'd 3+ token names where the middle slot is a full word (not a
       single-letter initial) — catches Hispanic double surnames such as
       ``Angelica Caraballo Santiago`` without escalating ``John Q. Smith``.
    3. Non-Latin script characters (e.g. Devanagari, CJK, Cyrillic, Arabic).
    4. Optionally (``escalate_two_token_uncomma=True``), uncomma'd 2-token
       names (useful when escalating to local ``ParsernaamBackend`` to catch
       ``last_first`` inversions like ``Kim Yeon`` or ``Smith John``).

    Rows flagged as ``hygiene.is_organization`` are not escalated to a
    person-name parser.
    """
    if hygiene.is_organization:
        return False

    if not hygiene.last_only and not parsed.last:
        return True

    if _has_non_latin_letters(hygiene.cleaned):
        return True

    if "," not in hygiene.cleaned:
        if parsed.middle:
            middle_tokens = [tok.rstrip(".") for tok in parsed.middle.split()]
            if any(len(tok) > 1 for tok in middle_tokens):
                return True
        if escalate_two_token_uncomma and len(hygiene.cleaned.split()) == 2:
            return True

    return False


class CascadeBackend:
    """Run a fast primary parser and escalate only ambiguous rows."""

    name = "cascade"

    def __init__(
        self,
        escalator: ParserBackend,
        *,
        primary: ParserBackend | None = None,
        should_escalate: Callable[[HygieneResult, CleanedName], bool] = is_ambiguous,
    ) -> None:
        self.primary: ParserBackend = primary or NameparserBackend()
        self.escalator = escalator
        self.should_escalate = should_escalate
        self.last_batch_stats = CascadeStats(total=0, escalated=0)

    def parse_one(self, hygiene: HygieneResult) -> CleanedName:
        """Parse a single name, escalating if ambiguous."""
        return self.parse_batch([hygiene])[0]

    def parse_batch(self, items: Sequence[HygieneResult]) -> list[CleanedName]:
        """Parse a batch, sending only ambiguous rows to the escalator."""
        if not items:
            self.last_batch_stats = CascadeStats(total=0, escalated=0)
            return []

        primary_results = self.primary.parse_batch(items)
        escalate_indices = [
            idx
            for idx, (item, parsed) in enumerate(
                zip(items, primary_results, strict=True)
            )
            if self.should_escalate(item, parsed)
        ]

        self.last_batch_stats = CascadeStats(
            total=len(items),
            escalated=len(escalate_indices),
        )

        if not escalate_indices:
            return primary_results

        escalated_items = [items[idx] for idx in escalate_indices]
        escalated_results = self.escalator.parse_batch(escalated_items)

        merged = list(primary_results)
        for idx, res in zip(escalate_indices, escalated_results, strict=True):
            merged[idx] = res
        return merged

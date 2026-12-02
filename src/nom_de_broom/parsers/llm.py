"""Optional LLM parser backend with shipped prompt, schema, and adapters.

Delegates transport, caching, spend caps, and async batching to
``gojiplus/museclient`` or ``gojiplus/batchlane`` (or any custom callable).
"""

import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Self

from nom_de_broom.hygiene import HygieneResult
from nom_de_broom.models import CleanedName
from nom_de_broom.parsers.base import ParserBackend, build_cleaned_name
from nom_de_broom.parsers.rule import NameparserBackend

NAME_PARSE_SYSTEM_PROMPT = (
    "You parse a single human name into structured components. "
    "Return a JSON object with keys: title, first, middle, last, suffix, "
    "roman_numeral, nickname. Use empty strings for absent fields. "
    "Preserve compound and multi-word surnames in `last`:\n"
    "- Hispanic double surnames without commas (e.g. 'Angelica Caraballo Santiago' "
    "-> first='Angelica', middle='', last='Caraballo Santiago'; "
    "'VICTOR ORTEGA JIMENEZ' -> first='VICTOR', middle='', last='ORTEGA JIMENEZ').\n"
    "- Surname particles stay attached to `last` (e.g. 'De La Cruz', 'Van Der Meer').\n"
    "- East Asian family-first names (e.g. 'Kim Yeon') put the family name in `last`.\n"
    "- Put generational Roman numerals (II, III, IV) in `roman_numeral` and "
    "suffixes (Jr., Sr., PhD) in `suffix`.\n"
    "- Do not invent or translate characters; keep the spelling from the input."
)

NAME_PARSE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "first": {"type": "string"},
        "middle": {"type": "string"},
        "last": {"type": "string"},
        "suffix": {"type": "string"},
        "roman_numeral": {"type": "string"},
        "nickname": {"type": "string"},
    },
    "required": [
        "title",
        "first",
        "middle",
        "last",
        "suffix",
        "roman_numeral",
        "nickname",
    ],
    "additionalProperties": False,
}

BatchCompleteFn = Callable[[Sequence[str]], Sequence[Mapping[str, Any] | str | None]]


_REQUIRED_FIELDS = tuple(NAME_PARSE_JSON_SCHEMA["required"])


def _parse_llm_payload(raw: Mapping[str, Any] | str | None) -> Mapping[str, Any] | None:
    if raw is None:
        return None
    if isinstance(raw, Mapping):
        parsed: Any = raw
    else:
        text = raw.strip()
        if text.startswith("```"):
            lines = [
                line for line in text.splitlines() if not line.strip().startswith("```")
            ]
            text = "\n".join(lines).strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return None
    if not isinstance(parsed, Mapping):
        return None
    if set(parsed.keys()) != set(_REQUIRED_FIELDS):
        return None
    if not all(isinstance(parsed[field], str) for field in _REQUIRED_FIELDS):
        return None
    if not (parsed["first"].strip() or parsed["last"].strip()):
        return None
    return parsed


class LLMParserBackend:
    """Structured LLM name parser with museclient and batchlane adapters."""

    name = "llm"

    def __init__(
        self,
        complete_batch: BatchCompleteFn,
        *,
        fallback: ParserBackend | None = None,
        parser_name: str = "llm",
    ) -> None:
        self._complete_batch = complete_batch
        self.fallback: ParserBackend = fallback or NameparserBackend()
        self.name = parser_name

    @classmethod
    def from_museclient(
        cls,
        client: Any,
        *,
        max_completion_tokens: int = 256,
        reasoning_effort: str = "low",
        fallback: ParserBackend | None = None,
    ) -> Self:
        """Create an LLM backend backed by ``museclient.Client``."""

        def _run(prompts: Sequence[str]) -> list[Mapping[str, Any] | str | None]:
            out: list[Mapping[str, Any] | str | None] = []
            for prompt in prompts:
                messages = [
                    {"role": "system", "content": NAME_PARSE_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ]
                try:
                    answer = client.complete(
                        messages,
                        schema=NAME_PARSE_JSON_SCHEMA,
                        max_completion_tokens=max_completion_tokens,
                        reasoning_effort=reasoning_effort,
                    )
                except Exception:
                    answer = None
                out.append(answer)
            return out

        return cls(_run, fallback=fallback, parser_name="llm:museclient")

    @classmethod
    def from_batchlane(
        cls,
        model: str,
        *,
        fallback: ParserBackend | None = None,
        **map_kwargs: Any,
    ) -> Self:
        """Create an LLM backend backed by ``batchlane.map``."""
        try:
            import batchlane as bl  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "LLMParserBackend.from_batchlane requires batchlane. "
                "Install it with: uv add 'nom-de-broom[llm]' or pip install batchlane"
            ) from exc

        def _run(prompts: Sequence[str]) -> list[Mapping[str, Any] | str | None]:
            user_prompts = [
                f"Parse this name into JSON:\n{prompt}" for prompt in prompts
            ]
            return list(
                bl.map(
                    model,
                    user_prompts,
                    system=NAME_PARSE_SYSTEM_PROMPT,
                    **map_kwargs,
                )
            )

        return cls(_run, fallback=fallback, parser_name=f"llm:batchlane:{model}")

    def parse_one(self, hygiene: HygieneResult) -> CleanedName:
        """Parse a single normalized name via the configured LLM adapter."""
        return self.parse_batch([hygiene])[0]

    def parse_batch(self, items: Sequence[HygieneResult]) -> list[CleanedName]:
        """Parse a batch of normalized names via the configured LLM adapter."""
        if not items:
            return []

        to_query_indices = [
            i for i, item in enumerate(items) if not item.last_only and item.cleaned
        ]
        answers_by_index: dict[int, Mapping[str, Any] | str | None] = {}
        if to_query_indices:
            prompts = [items[i].cleaned for i in to_query_indices]
            raw_answers = list(self._complete_batch(prompts))
            if len(raw_answers) != len(prompts):
                raise ValueError(
                    f"LLM backend returned {len(raw_answers)} answers "
                    f"for {len(prompts)} inputs"
                )
            answers_by_index = dict(zip(to_query_indices, raw_answers, strict=True))

        results: list[CleanedName] = []
        for idx, item in enumerate(items):
            if item.last_only:
                results.append(self.fallback.parse_one(item))
                continue
            payload = _parse_llm_payload(answers_by_index.get(idx))
            if payload is None:
                results.append(self.fallback.parse_one(item))
                continue

            results.append(
                build_cleaned_name(
                    first=str(payload.get("first") or ""),
                    middle=str(payload.get("middle") or ""),
                    last=str(payload.get("last") or ""),
                    hygiene=item,
                    roman_numeral=str(payload.get("roman_numeral") or ""),
                    title=str(payload.get("title") or ""),
                    suffix=str(payload.get("suffix") or ""),
                    nickname=str(payload.get("nickname") or ""),
                    parser_used=self.name,
                    model_score=None,
                )
            )
        return results

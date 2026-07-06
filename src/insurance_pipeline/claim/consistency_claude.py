"""Documented stub for the ARCHITECTURE-named provider (``claude-opus-4-8``).

Not implemented — the user's live credential today is an OpenAI key (see
:mod:`consistency_openai`); this class exists so the drop-in shape is on
record and swapping providers later is a one-line change in
``claim/config.py``, never a change to the orchestrator, schema, or prompt
contract. Implementing this is tracked as an ARCHITECTURE.md errata follow-up.
"""
from __future__ import annotations

from dataclasses import dataclass

from .consistency import ConsistencyRequest
from .schema import ConsistencyResult


def available() -> bool:
    return False


@dataclass
class ClaudeConsistencyClient:
    """Intended shape: ``messages.parse()`` against ``claude-opus-4-8`` with
    the same :data:`~insurance_pipeline.claim.consistency.CONSISTENCY_PROMPT_V1`
    system prompt and the same citation-required agreement-flag contract as
    :class:`~insurance_pipeline.claim.consistency_openai.OpenAIConsistencyClient`,
    so swapping providers changes zero downstream code."""

    model: str = "claude-opus-4-8"

    def check(self, request: ConsistencyRequest) -> ConsistencyResult:
        raise NotImplementedError(
            "ClaudeConsistencyClient is a documented drop-in stub, not yet "
            "implemented — use OpenAIConsistencyClient (the live credential "
            "today). See ARCHITECTURE.md errata."
        )

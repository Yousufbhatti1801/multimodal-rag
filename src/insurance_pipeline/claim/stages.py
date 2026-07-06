"""Stage contracts (ARCHITECTURE §5).

Each stage is a typed input → typed output unit, independently runnable and
evaluable, so any component can be swapped or benchmarked in isolation. Stages
emit **signals**; only the orchestrator/decision layer produces a
recommendation, and any stage failure routes the claim to review (§7).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Protocol, runtime_checkable

from insurance_pipeline.ingestion.schema import Detection

from .schema import Claim, ClaimPhoto, ConsistencyResult, DuplicateHit, ImageFinding, PrecedentHit


@dataclass
class PerImageSignals:
    """The slice of an :class:`ImageFinding` one per-image stage fills.

    ``None`` means "this stage does not produce that signal" — the orchestrator
    merges slices from all stages into one finding. A stage that *ran* but found
    nothing returns an empty list / explicit value, never ``None``.
    """

    detections: Optional[list[Detection]] = None
    severity_band: Optional[str] = None
    tamper_signals: Optional[list[str]] = None
    duplicate_hits: Optional[list[DuplicateHit]] = None


class StageError(Exception):
    """Raised by a stage that cannot produce its signals.

    The orchestrator converts any raise into a `review` route plus an audit
    entry — the pipeline fails safe, never fails open (ARCHITECTURE §7).
    """

    def __init__(self, stage_name: str, message: str) -> None:
        super().__init__(f"{stage_name}: {message}")
        self.stage_name = stage_name


@runtime_checkable
class PerImageStage(Protocol):
    """Per-photo perception stage (detection, severity, tamper, duplicate)."""

    name: str

    def run(self, photo: ClaimPhoto) -> PerImageSignals: ...


@runtime_checkable
class PerClaimStage(Protocol):
    """Per-claim stage needing the whole bundle (consistency check).

    ``precedents`` (Phase 6) is optional grounding context from precedent
    retrieval — a stage that doesn't use it (or when the RAG store is empty)
    simply ignores the empty default; this keeps the protocol stable for
    non-consistency per-claim stages too.
    """

    name: str

    def run(
        self,
        claim: Claim,
        findings: list[ImageFinding],
        precedents: list[PrecedentHit] = [],  # noqa: B006 - Protocol method, never mutated
    ) -> ConsistencyResult: ...


@dataclass
class NullDetector:
    """Walking-skeleton detector: emits no boxes, keeps the spine runnable
    anywhere with zero ML dependencies. Replaced by the trained detector when
    the ``detection`` extra is installed (Phase 2)."""

    name: str = field(default="detection", init=False)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        return PerImageSignals(detections=[])

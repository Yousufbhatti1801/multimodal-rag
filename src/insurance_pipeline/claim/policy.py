"""The versioned routing policy (ARCHITECTURE §6).

Thresholds are configurable policy, not magic numbers — they require
business/regulatory sign-off before go-live (SCOPE §6, §8.2). The applied
``version`` is recorded on every :class:`ClaimAssessment` and audit record so
each recommendation is reconstructable after the fact.

``decide()`` is a pure, deterministic function: named signals → a score via
per-signal weights → a fail-safe override list evaluated *after* scoring.
Every reason names the signal that produced it — this is what makes the
layer inspectable rather than an opaque aggregator (SCOPE §6).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .constants import REC_APPROVE, REC_REJECT, REC_REVIEW, SIG_DAMAGE_DETECTED
from .schema import ClaimAssessment, ConsistencyResult, PrecedentHit  # noqa: F401

PLACEHOLDER_VERSION = "v0-placeholder"

# Default hard signals — any one of these forces `review` regardless of
# score. Names, not prefixes: duplicate/tamper stages emit exact strings
# (see duplicate.py's f"duplicate_{method}_hit" and tamper.py's SIG_* names).
DEFAULT_HARD_SIGNALS: tuple[str, ...] = (
    "exif_software_editor",
    "exif_timestamp_incident_mismatch",
    "exif_datetime_inconsistent",
    "jpeg_double_compression_suspect",
    "duplicate_phash_hit",
    "duplicate_embedding_hit",
)

# Per-signal weights contributing to the approve-leaning score (0.0-1.0
# scale before clamping). Only signals named here move the score; anything
# else is inert unless it's also a hard signal. Pending business/regulatory
# sign-off (ARCH §9.8) — placeholders, not engineering constants.
DEFAULT_SIGNAL_WEIGHTS: dict[str, float] = {
    SIG_DAMAGE_DETECTED: 0.3,
    "consistency_agrees": 0.3,
    "precedent_support": 0.1,
}
DEFAULT_CONFLICT_WEIGHTS: dict[str, float] = {
    "consistency_disagrees": -0.5,
    "precedent_conflict": -0.1,
}


@dataclass
class RoutingPolicy:
    """Named thresholds + hard-signal lists, loadable from a versioned JSON file."""

    version: str = PLACEHOLDER_VERSION
    # Perception gates.
    min_detection_confidence: float = 0.5
    min_severity_confidence: float = 0.5
    # Precedent retrieval (ARCHITECTURE §4.9): a signal/context gate, not a verdict input.
    precedent_k: int = 3
    precedent_min_similarity: float = 0.6
    # Decision cutoffs (Phase 8 scoring; placeholders pending sign-off, ARCH §9.8).
    approve_score: float = 0.8
    reject_score: float = 0.2
    # A minimum bar for "enough signal fired to say anything at all" — must
    # be lower than the approve/reject gap from neutral (0.5), or the
    # inconclusive-review band between reject_score and approve_score
    # becomes unreachable (every score would either miss the floor or
    # already clear a cutoff). Confidence = distance from the neutral
    # midpoint, so it does not conflate "low score" with "unclear score".
    confidence_floor: float = 0.15
    # Signals that force `review` regardless of score (never auto-reject on a signal).
    hard_signals: list[str] = field(default_factory=lambda: list(DEFAULT_HARD_SIGNALS))
    signal_weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_SIGNAL_WEIGHTS))
    conflict_weights: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_CONFLICT_WEIGHTS)
    )
    notes: str = "Placeholder thresholds — pending business/regulatory sign-off."

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RoutingPolicy":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})

    @classmethod
    def from_json(cls, path: Path | str) -> "RoutingPolicy":
        with Path(path).open() as f:
            return cls.from_dict(json.load(f))

    def to_json(self, path: Path | str) -> None:
        with Path(path).open("w") as f:
            json.dump(self.to_dict(), f, indent=2)
            f.write("\n")


def _precedent_signal(precedents: list[PrecedentHit], policy: RoutingPolicy) -> Optional[str]:
    """Precedent contributes a soft signal only when at least one hit clears
    the similarity bar — weak/no matches contribute nothing (ARCHITECTURE
    §4.9: context, never a verdict input on its own)."""
    strong = [p for p in precedents if p.similarity >= policy.precedent_min_similarity]
    if not strong:
        return None
    decisions = {p.final_decision for p in strong}
    if decisions == {"approved"}:
        return "precedent_support"
    if "rejected" in decisions or "review" in decisions:
        return "precedent_conflict"
    return None


def score_signals(
    policy: RoutingPolicy,
    fraud_signals: list[str],
    consistency: ConsistencyResult,
    precedents: list[PrecedentHit],
) -> tuple[float, list[str]]:
    """Pure scoring: named signals → (score, reasons). No fail-safe logic
    here — :func:`decide` applies overrides after this returns."""
    score = 0.5  # neutral prior; signals move it up or down
    reasons: list[str] = []

    if SIG_DAMAGE_DETECTED in fraud_signals:
        w = policy.signal_weights.get(SIG_DAMAGE_DETECTED, 0.0)
        score += w
        reasons.append(f"signal raised: {SIG_DAMAGE_DETECTED} (+{w:.2f})")

    if consistency.overall_consistent is True:
        w = policy.signal_weights.get("consistency_agrees", 0.0)
        score += w
        reasons.append(f"signal raised: consistency_agrees (+{w:.2f})")
    elif consistency.overall_consistent is False:
        w = policy.conflict_weights.get("consistency_disagrees", 0.0)
        score += w
        reasons.append(f"signal raised: consistency_disagrees ({w:+.2f})")

    precedent_signal = _precedent_signal(precedents, policy)
    if precedent_signal == "precedent_support":
        w = policy.signal_weights.get("precedent_support", 0.0)
        score += w
        reasons.append(f"signal raised: precedent_support (+{w:.2f})")
    elif precedent_signal == "precedent_conflict":
        w = policy.conflict_weights.get("precedent_conflict", 0.0)
        score += w
        reasons.append(f"signal raised: precedent_conflict ({w:+.2f})")

    for sig in fraud_signals:
        if sig == SIG_DAMAGE_DETECTED:
            continue  # already scored above
        reasons.append(f"signal raised: {sig}")

    return max(0.0, min(1.0, score)), reasons


def decide(
    policy: RoutingPolicy,
    fraud_signals: list[str],
    stage_failures: list[str],
    precheck_failures: list[str],
    consistency: Optional[ConsistencyResult] = None,
    precedents: Optional[list[PrecedentHit]] = None,
) -> tuple[str, float, list[str]]:
    """Transparent scoring + an ordered fail-safe override list.

    Returns ``(recommendation, confidence, reasons)`` — every reason names
    the signal/override that produced it (SCOPE §6: inspectable, not an
    opaque aggregator). Overrides are evaluated in a fixed order, each
    documented with *why* it must run before the next:

    1. pre-check failure — nothing downstream ran; there is no basis to score.
    2. stage failure — a component didn't produce its signal; scoring on a
       partial signal set would be misleading.
    3. any hard signal present — tamper/duplicate hits are fraud-adjacent by
       design; policy never auto-rejects on a signal, but it must not
       auto-approve past one either.
    4. `overall_consistent is None` — undecidable consistency is not "no
       finding", it's missing evidence; scoring would treat silence as
       agreement, which is exactly the failure mode fail-safe exists to
       prevent.
    5. confidence below the floor — the score doesn't clear the bar for
       finalizing an automated recommendation either way.

    Only after all five clear can the score itself pick `approve`/`reject`.
    """
    consistency = consistency if consistency is not None else ConsistencyResult.undecided("")
    precedents = precedents or []
    reasons: list[str] = []

    for pf in precheck_failures:
        reasons.append(f"pre-check failed: {pf}")
    if precheck_failures:
        return REC_REVIEW, 0.0, reasons

    for sf in stage_failures:
        reasons.append(f"component failure: {sf}")
    if stage_failures:
        return REC_REVIEW, 0.0, reasons

    score, signal_reasons = score_signals(policy, fraud_signals, consistency, precedents)
    reasons.extend(signal_reasons)
    # Confidence is distance from the ambiguous midpoint (0.5), not the raw
    # score — a score near 0.0 is a *confident* reject, not "low confidence".
    # Using the raw score as confidence would make reject unreachable
    # whenever reject_score < confidence_floor (the common case).
    confidence = abs(score - 0.5) * 2

    hit_hard_signals = [s for s in fraud_signals if s in policy.hard_signals]
    if hit_hard_signals:
        reasons.append(
            f"hard signal(s) forced review: {', '.join(hit_hard_signals)}"
        )
        return REC_REVIEW, confidence, reasons

    if consistency.overall_consistent is None:
        reasons.append("missing evidence: consistency could not be determined")
        return REC_REVIEW, confidence, reasons

    if confidence < policy.confidence_floor:
        reasons.append(
            f"confidence {confidence:.2f} below floor {policy.confidence_floor:.2f}"
        )
        return REC_REVIEW, confidence, reasons

    if score >= policy.approve_score:
        reasons.append(f"score {score:.2f} clears approve threshold {policy.approve_score:.2f}")
        return REC_APPROVE, confidence, reasons

    if score <= policy.reject_score:
        reasons.append(f"score {score:.2f} at/below reject threshold {policy.reject_score:.2f}")
        return REC_REJECT, confidence, reasons

    reasons.append(f"score {score:.2f} inconclusive — routed to human review")
    return REC_REVIEW, confidence, reasons

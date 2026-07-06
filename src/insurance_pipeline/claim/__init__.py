"""Claim-verification pipeline for Multimodal Insurance Claim Verification.

Built on top of ``insurance_pipeline.ingestion`` (ARCHITECTURE.md): a
:class:`Claim` bundle flows through per-image perception, a per-claim
consistency check, a transparent routing policy, and an append-only audit
log, producing a :class:`ClaimAssessment` for a human adjuster.

Typical use::

    from insurance_pipeline.claim import Claim, assess, build_stages
    from insurance_pipeline.claim.audit import AuditLog
    from insurance_pipeline.claim.policy import RoutingPolicy

    per_image, per_claim = build_stages()
    assessment = assess(claim, per_image, per_claim, RoutingPolicy(), AuditLog("audit.jsonl"))
"""
from __future__ import annotations

from .audit import AuditLog, read_audit
from .config import STAGES, build_stages, resolve_models_root
from .orchestrator import assess, rollup_severity, run_prechecks
from .policy import RoutingPolicy
from .schema import (
    Claim,
    ClaimAssessment,
    ClaimForm,
    ClaimPhoto,
    ConsistencyResult,
    Document,
    DuplicateHit,
    EvidenceLink,
    ImageFinding,
    PrecedentHit,
)
from .stages import NullDetector, PerImageSignals, StageError

__all__ = [
    # schema
    "Claim",
    "ClaimPhoto",
    "ClaimForm",
    "Document",
    "ClaimAssessment",
    "ImageFinding",
    "ConsistencyResult",
    "DuplicateHit",
    "EvidenceLink",
    "PrecedentHit",
    # stages
    "PerImageSignals",
    "StageError",
    "NullDetector",
    "STAGES",
    "build_stages",
    "resolve_models_root",
    # pipeline
    "assess",
    "run_prechecks",
    "rollup_severity",
    "RoutingPolicy",
    # audit
    "AuditLog",
    "read_audit",
]

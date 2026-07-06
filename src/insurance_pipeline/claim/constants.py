"""Shared constants for the claim-verification pipeline.

Pure literals only — this module imports nothing from the package so it can be
safely imported everywhere without cycles (mirrors ``ingestion.constants``).
"""
from __future__ import annotations

from typing import Final

# --------------------------------------------------------------------------- #
# Recommendation values (SCOPE §3.3). The system only recommends — a human
# adjuster owns every final decision (SCOPE §4.3).
# --------------------------------------------------------------------------- #
REC_APPROVE: Final = "approve"
REC_REVIEW: Final = "review"
REC_REJECT: Final = "reject"
RECOMMENDATIONS: Final[frozenset[str]] = frozenset({REC_APPROVE, REC_REVIEW, REC_REJECT})

# Severity bands, ordered least → most severe. Reuses the ingestion vocabulary
# (constants.SEVERITY_MAP values); the order drives the conservative claim-level
# roll-up (max band across photos).
SEVERITY_BANDS: Final[tuple[str, ...]] = ("minor", "moderate", "severe")

# --------------------------------------------------------------------------- #
# Stage keys — the claim/config.py registry and audit records key off these.
# --------------------------------------------------------------------------- #
STAGE_DETECTION: Final = "detection"
STAGE_SEVERITY: Final = "severity"
STAGE_TAMPER: Final = "tamper"
STAGE_DUPLICATE: Final = "duplicate"
STAGE_CONSISTENCY: Final = "consistency"
STAGE_PRECEDENT: Final = "precedent"

# --------------------------------------------------------------------------- #
# Named signals (ARCHITECTURE §6). Every reason on a ClaimAssessment ties back
# to one of these strings so the decision layer stays inspectable. Component
# signals (tamper_*, duplicate_*, consistency.*) are added by their phases;
# the spine-level signals below exist from the walking skeleton onward.
# --------------------------------------------------------------------------- #
SIG_PRECHECK_FAILED: Final = "precheck_failed"
SIG_STAGE_FAILURE: Final = "stage_failure"
SIG_MISSING_EVIDENCE: Final = "missing_evidence"
SIG_DAMAGE_DETECTED: Final = "damage_detected"

# Audit record statuses.
AUDIT_OK: Final = "ok"
AUDIT_STAGE_FAILED: Final = "stage_failed"
AUDIT_PRECHECK_FAILED: Final = "precheck_failed"

# Document types accepted as text context in v1 (SCOPE §3.2).
DOC_POLICE_REPORT: Final = "police_report"
DOC_REPAIR_ESTIMATE: Final = "repair_estimate"

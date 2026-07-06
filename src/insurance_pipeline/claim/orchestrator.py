"""Pipeline orchestration (ARCHITECTURE §5).

``assess`` is the single entry point: pre-checks → per-image stages →
per-claim stages → aggregation → decision → audit. This module is the one
place that maps ``None``/missing evidence/exceptions to a `review` route —
stages emit signals, never recommendations, and the pipeline fails safe
toward a human (SCOPE §6, ARCHITECTURE §7).
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Optional

from .audit import AuditLog, new_audit_id
from .constants import (
    AUDIT_OK,
    AUDIT_PRECHECK_FAILED,
    AUDIT_STAGE_FAILED,
    SEVERITY_BANDS,
    SIG_DAMAGE_DETECTED,
)
from .policy import RoutingPolicy, decide
from .schema import (
    Claim,
    ClaimAssessment,
    ConsistencyResult,
    EvidenceLink,
    ImageFinding,
    PrecedentHit,
)
from .stages import PerClaimStage, PerImageStage

if TYPE_CHECKING:  # avoids a hard import of the `duplicate` extra at module load
    from .precedent import PrecedentStage

_REQUIRED_FORM_FIELDS = ("policy_number", "incident_date", "description")


def run_prechecks(claim: Claim) -> list[str]:
    """Return human-readable failure strings; empty list means the claim may proceed."""
    failures: list[str] = []
    if not claim.photos:
        failures.append("no photos submitted")
    for photo in claim.photos:
        if not Path(photo.image_path).is_file():
            failures.append(f"photo not found: {photo.image_path}")
    for name in _REQUIRED_FORM_FIELDS:
        if not getattr(claim.form, name, ""):
            failures.append(f"form field missing: {name}")
    return failures


def rollup_severity(findings: list[ImageFinding]) -> Optional[str]:
    """Conservative claim-level band: the worst band seen across photos.

    All-``None`` rolls up to ``None`` (unknown → review pressure, not a guess).
    """
    bands = [f.severity_band for f in findings if f.severity_band in SEVERITY_BANDS]
    if not bands:
        return None
    return max(bands, key=SEVERITY_BANDS.index)


def _merge_finding(
    photo_path: str,
    per_image_stages: list[PerImageStage],
    claim: Claim,
    stage_failures: list[str],
) -> ImageFinding:
    """Run every per-image stage on one photo, merging each stage's slice."""
    finding = ImageFinding(image_path=photo_path)
    photo = next(p for p in claim.photos if p.image_path == photo_path)
    for stage in per_image_stages:
        try:
            signals = stage.run(photo)
        except Exception as exc:  # any raise → review + audit, never propagate
            stage_failures.append(f"{stage.name}: {exc}")
            continue
        if signals.detections is not None:
            finding.detections.extend(signals.detections)
        if signals.severity_band is not None:
            finding.severity_band = signals.severity_band
        if signals.tamper_signals is not None:
            finding.tamper_signals.extend(signals.tamper_signals)
        if signals.duplicate_hits is not None:
            finding.duplicate_hits.extend(signals.duplicate_hits)
    return finding


def assess(
    claim: Claim,
    per_image_stages: list[PerImageStage],
    per_claim_stages: list[PerClaimStage],
    policy: RoutingPolicy,
    audit: AuditLog,
    precedent_stage: "Optional[PrecedentStage]" = None,
) -> ClaimAssessment:
    """Run the full pipeline on one claim and write the audit record.

    Never raises for claim-level problems: every failure path produces a
    `review` assessment plus an audit entry. ``precedent_stage`` (Phase 6) is
    optional grounding context passed to per-claim stages — a lookup failure
    or empty store degrades to no precedents, never fails the claim.
    """
    audit_id = new_audit_id()
    stage_outputs: dict[str, object] = {}
    stage_failures: list[str] = []
    findings: list[ImageFinding] = []
    precedents: list[PrecedentHit] = []
    consistency = ConsistencyResult.undecided("consistency stage not run")
    assessment: Optional[ClaimAssessment] = None
    status = AUDIT_OK

    try:
        precheck_failures = run_prechecks(claim)
        stage_outputs["prechecks"] = precheck_failures

        if not precheck_failures:
            # Per-photo perception (the loop is the future parallelism seam, §5).
            for photo in claim.photos:
                findings.append(
                    _merge_finding(photo.image_path, per_image_stages, claim, stage_failures)
                )

            if precedent_stage is not None:
                precedents = precedent_stage.search(claim, findings)

            # Per-claim stages (need the whole bundle).
            for stage in per_claim_stages:
                try:
                    consistency = stage.run(claim, findings, precedents)
                except Exception as exc:
                    stage_failures.append(f"{stage.name}: {exc}")
                    consistency = ConsistencyResult.undecided(
                        f"consistency stage failed: {exc}"
                    )

        # Aggregation: collate claim-level signals.
        fraud_signals: list[str] = []
        evidence_links: list[EvidenceLink] = []
        for f in findings:
            fraud_signals.extend(f.tamper_signals)
            fraud_signals.extend(
                f"duplicate_{h.method}_hit" for h in f.duplicate_hits
            )
            if f.detections:
                fraud_signals.append(SIG_DAMAGE_DETECTED)
            for det in f.detections:
                evidence_links.append(
                    EvidenceLink(
                        image_path=f.image_path,
                        bbox_xywh=det.bbox_xywh,
                        signal=SIG_DAMAGE_DETECTED,
                    )
                )

        recommendation, confidence, reasons = decide(
            policy, fraud_signals, stage_failures, precheck_failures, consistency, precedents
        )

        assessment = ClaimAssessment(
            claim_id=claim.claim_id,
            audit_id=audit_id,
            policy_version=policy.version,
            per_image=findings,
            consistency=consistency,
            fraud_signals=fraud_signals,
            severity_band=rollup_severity(findings),
            recommendation=recommendation,
            confidence=confidence,
            reasons=reasons,
            evidence_links=evidence_links,
            precedents=precedents,
        )

        if precheck_failures:
            status = AUDIT_PRECHECK_FAILED
        elif stage_failures:
            status = AUDIT_STAGE_FAILED
        stage_outputs["stage_failures"] = stage_failures
        stage_outputs["consistency"] = consistency.agreement_flags
        return assessment
    except Exception as exc:  # truly unexpected — still fail safe and audit it
        status = AUDIT_STAGE_FAILED
        stage_failures.append(f"orchestrator: {exc}")
        assessment = ClaimAssessment(
            claim_id=claim.claim_id,
            audit_id=audit_id,
            policy_version=policy.version,
            per_image=findings,
            consistency=ConsistencyResult.undecided(f"pipeline failure: {exc}"),
            fraud_signals=[],
            severity_band=None,
            recommendation="review",
            confidence=0.0,
            reasons=[f"component failure: orchestrator: {exc}"],
            evidence_links=[],
        )
        return assessment
    finally:
        # Written on every run, including failures (ARCHITECTURE §4.8).
        audit.append(
            audit_id=audit_id,
            claim_id=claim.claim_id,
            policy_version=policy.version,
            status=status,
            stage_outputs=stage_outputs,
            assessment=assessment.to_dict() if assessment is not None else None,
            errors=stage_failures,
        )

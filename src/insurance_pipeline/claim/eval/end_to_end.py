"""End-to-end pipeline eval (ARCHITECTURE §7, Phase 8 release gate):
recommendation precision/recall against a labeled synthetic claim set, the
**triage rate** (fraction not routed to review — the baseline metric named
in the plan), and a **precedent ablation** (with vs. without RAG context).

The labeled set is built from ``severity_folder`` with a simple ground-truth
rule (documented, not a business decision): a photo with detected damage and
a plausible severity is "should approve"; anything else is conservatively
"should review". This is a v0 eval harness — real go-live thresholds are a
business/regulatory decision (ARCH §9.1/§9.8), not asserted here.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from insurance_pipeline.ingestion.loaders.severity import load_severity_folder

from ..config import build_stages
from ..constants import REC_APPROVE, REC_REJECT, REC_REVIEW
from ..policy import RoutingPolicy
from ..schema import Claim, ClaimForm, ClaimPhoto
from ..stages import PerClaimStage, PerImageStage


@dataclass
class LabeledClaim:
    claim: Claim
    expected: str  # "approve" | "review" | "reject"


def build_synthetic_labeled_claims(
    data_root: Optional[Path | str] = None, limit: Optional[int] = None
) -> list[LabeledClaim]:
    """Every ``severity_folder`` sample becomes a one-photo synthetic claim.
    Ground-truth rule: minor/moderate damage with a plausible description →
    expect approve; anything unlabeled or severe → expect review (a severe
    claim is exactly the case a real policy would send to a human)."""
    from insurance_pipeline.ingestion.config import resolve_data_root

    root = resolve_data_root(data_root)
    claims = []
    for i, sample in enumerate(load_severity_folder(root)):
        band = sample.labels.severity
        expected = REC_APPROVE if band in ("minor", "moderate") else REC_REVIEW
        claim = Claim(
            claim_id=f"e2e-synthetic-{i}",
            photos=[ClaimPhoto(image_path=sample.image_path)],
            form=ClaimForm(
                policy_number=f"POL-E2E-{i}",
                incident_date="2026-06-30",
                location="Karachi",
                description=f"Vehicle exterior damage, {band or 'unknown'} severity.",
            ),
        )
        claims.append(LabeledClaim(claim=claim, expected=expected))
        if limit is not None and len(claims) >= limit:
            break
    return claims


def _run_one(
    labeled: LabeledClaim,
    per_image: list[PerImageStage],
    per_claim: list[PerClaimStage],
    policy: RoutingPolicy,
    audit,
    precedent_stage=None,
) -> str:
    from ..orchestrator import assess

    result = assess(labeled.claim, per_image, per_claim, policy, audit, precedent_stage)
    return result.recommendation


def evaluate(
    labeled_claims: list[LabeledClaim],
    policy: RoutingPolicy,
    audit,
    stage_keys: Optional[list[str]] = None,
    with_precedent: bool = True,
) -> dict[str, Any]:
    """Run the full pipeline over every labeled claim and report precision/
    recall per recommendation class, plus the triage rate."""
    from ..config import build_precedent_stage, precedent_available

    predictions = []
    for labeled in labeled_claims:
        per_image, per_claim = build_stages(
            stage_keys, claim_id=labeled.claim.claim_id, incident_date=labeled.claim.form.incident_date
        )
        precedent_stage = (
            build_precedent_stage(k=policy.precedent_k, min_similarity=policy.precedent_min_similarity)
            if with_precedent and precedent_available()
            else None
        )
        rec = _run_one(labeled, per_image, per_claim, policy, audit, precedent_stage)
        predictions.append((labeled.expected, rec))

    return _score(predictions)


def _score(predictions: list[tuple[str, str]]) -> dict[str, Any]:
    classes = (REC_APPROVE, REC_REVIEW, REC_REJECT)
    per_class: dict[str, dict[str, Optional[float]]] = {}
    for cls in classes:
        tp = sum(1 for exp, pred in predictions if exp == cls and pred == cls)
        fp = sum(1 for exp, pred in predictions if exp != cls and pred == cls)
        fn = sum(1 for exp, pred in predictions if exp == cls and pred != cls)
        precision = tp / (tp + fp) if (tp + fp) else None
        recall = tp / (tp + fn) if (tp + fn) else None
        per_class[cls] = {"precision": precision, "recall": recall, "support": tp + fn}

    n = len(predictions)
    triage_rate = (
        sum(1 for _, pred in predictions if pred != REC_REVIEW) / n if n else 0.0
    )
    return {
        "num_claims": n,
        "per_class": per_class,
        "triage_rate": triage_rate,
    }


def evaluate_with_ablation(
    labeled_claims: list[LabeledClaim],
    policy: RoutingPolicy,
    audit,
    stage_keys: Optional[list[str]] = None,
) -> dict[str, Any]:
    """With-vs-without-precedent ablation (ARCHITECTURE §4.9 risk: measure
    whether precedent actually helps, don't just assume it does)."""
    with_precedent = evaluate(labeled_claims, policy, audit, stage_keys, with_precedent=True)
    without_precedent = evaluate(labeled_claims, policy, audit, stage_keys, with_precedent=False)
    return {"with_precedent": with_precedent, "without_precedent": without_precedent}


def write_report(report: dict[str, Any], out_path: Path | str) -> None:
    with Path(out_path).open("w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")

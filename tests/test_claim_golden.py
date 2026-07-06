"""Golden-file test: a fixed claim + fixed fake stage outputs must produce a
byte-stable ClaimAssessment (locks explainability output the way ingestion
locks counts, per the plan's Phase 8 release gate). ``audit_id`` is
excluded — it's a fresh uuid4 every run by design."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from insurance_pipeline.claim import AuditLog, Claim, RoutingPolicy, assess
from insurance_pipeline.claim.schema import ClaimPhoto, ConsistencyResult, ImageFinding
from insurance_pipeline.claim.stages import PerImageSignals
from insurance_pipeline.ingestion.schema import Detection

GOLDEN_PATH = Path(__file__).parent / "fixtures" / "golden_assessment.json"


@dataclass
class GoldenDetector:
    name: str = field(default="detection", init=False)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        return PerImageSignals(
            detections=[Detection([10.0, 10.0, 40.0, 40.0], "Scratch", "damage_type")]
        )


@dataclass
class GoldenConsistency:
    name: str = field(default="consistency", init=False)

    def run(
        self, claim: Claim, findings: list[ImageFinding], precedents: list = []
    ) -> ConsistencyResult:
        return ConsistencyResult(
            agreement_flags={"damage_type": True},
            rationale="the scratch is visible on the front-left door",
            overall_consistent=True,
        )


def _golden_claim() -> Claim:
    image_path = str(Path(__file__).parent / "fixtures" / "duplicate_data" / "original.jpg")
    return Claim.from_dict(
        {
            "claim_id": "golden-claim-001",
            "photos": [{"image_path": image_path}],
            "form": {
                "policy_number": "POL-GOLDEN",
                "incident_date": "2026-06-30",
                "location": "Karachi",
                "description": "Scratch on the front-left door.",
                "claimed_amount": 250.0,
                "damage_type_claimed": "scratch",
            },
        }
    )


def _normalize(payload: dict) -> dict:
    payload = dict(payload)
    payload.pop("audit_id", None)
    return payload


def test_golden_assessment_is_byte_stable(tmp_path):
    """If this fails after an intentional policy/schema change, regenerate
    with: python -c "..." (see module docstring) and review the diff before
    committing — a golden-file change must be a deliberate, reviewed choice.
    """
    claim = _golden_claim()
    audit = AuditLog(tmp_path / "audit.jsonl")
    policy = RoutingPolicy()

    result = assess(claim, [GoldenDetector()], [GoldenConsistency()], policy, audit)
    actual = _normalize(result.to_dict())

    expected = _normalize(json.loads(GOLDEN_PATH.read_text()))
    assert actual == expected

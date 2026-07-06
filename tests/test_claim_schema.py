from insurance_pipeline.claim import (
    Claim,
    ClaimAssessment,
    ConsistencyResult,
    DuplicateHit,
    EvidenceLink,
    ImageFinding,
    PrecedentHit,
)
from insurance_pipeline.ingestion import Detection


def test_claim_roundtrip(claim_dict):
    c = Claim.from_dict(claim_dict)
    assert Claim.from_dict(c.to_dict()) == c
    assert c.form.policy_number == "POL-123"
    assert len(c.photos) == 2
    assert c.documents[0].doc_type == "repair_estimate"


def test_claim_from_dict_tolerates_missing_optionals(claim_dict):
    claim_dict["form"].pop("claimed_amount")
    claim_dict["form"].pop("vehicle_details")
    claim_dict.pop("documents")
    claim_dict.pop("received_at")
    c = Claim.from_dict(claim_dict)
    assert c.form.claimed_amount is None
    assert c.form.vehicle_details == {}
    assert c.documents == []
    assert c.received_at == ""


def test_assessment_roundtrip():
    a = ClaimAssessment(
        claim_id="claim-1",
        audit_id="abc123",
        policy_version="v0-placeholder",
        per_image=[
            ImageFinding(
                image_path="/abs/p.jpg",
                detections=[Detection([1, 2, 3, 4], "Scratch", "damage_type")],
                severity_band="minor",
                tamper_signals=["exif_missing"],
                duplicate_hits=[DuplicateHit("claim-0", 0.98, "phash")],
            )
        ],
        consistency=ConsistencyResult(
            agreement_flags={"damage_type": True, "date": None},
            rationale="photo shows a scratch matching the description",
            overall_consistent=True,
        ),
        fraud_signals=["exif_missing"],
        severity_band="minor",
        recommendation="review",
        confidence=0.4,
        reasons=["signal raised: exif_missing"],
        evidence_links=[EvidenceLink("/abs/p.jpg", [1.0, 2.0, 3.0, 4.0], "damage_detected")],
        precedents=[
            PrecedentHit(
                matched_claim_id="claim-old-1",
                similarity=0.82,
                final_decision="approved",
                rationale="similar minor scratch claim",
            )
        ],
    )
    assert ClaimAssessment.from_dict(a.to_dict()) == a


def test_assessment_precedents_default_to_empty_list():
    a = ClaimAssessment(
        claim_id="claim-1",
        audit_id="abc123",
        policy_version="v0-placeholder",
        per_image=[],
        consistency=ConsistencyResult.undecided("not run"),
        fraud_signals=[],
        severity_band=None,
        recommendation="review",
        confidence=0.0,
        reasons=[],
    )
    assert a.precedents == []


def test_undecided_consistency_is_none():
    r = ConsistencyResult.undecided("stage not run")
    assert r.overall_consistent is None
    assert r.agreement_flags == {}

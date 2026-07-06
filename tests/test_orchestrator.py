from dataclasses import dataclass, field

from insurance_pipeline.claim import (
    AuditLog,
    Claim,
    NullDetector,
    PerImageSignals,
    RoutingPolicy,
    assess,
    read_audit,
    rollup_severity,
    run_prechecks,
)
from insurance_pipeline.claim.schema import ClaimPhoto, ImageFinding
from insurance_pipeline.ingestion import Detection


@dataclass
class FakeDetector:
    name: str = field(default="detection", init=False)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        return PerImageSignals(
            detections=[Detection([10, 10, 50, 50], "Scratch", "damage_type")]
        )


@dataclass
class FakeSeverity:
    name: str = field(default="severity", init=False)
    band: str = "minor"

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        return PerImageSignals(severity_band=self.band)


@dataclass
class RaisingStage:
    name: str = field(default="detection", init=False)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        raise RuntimeError("model artifact missing")


def _assess(claim_dict, tmp_path, per_image):
    claim = Claim.from_dict(claim_dict)
    audit = AuditLog(tmp_path / "audit.jsonl")
    result = assess(claim, per_image, [], RoutingPolicy(), audit)
    return result, list(read_audit(audit.path))


def test_no_consistency_stage_routes_to_review_as_missing_evidence(claim_dict, tmp_path):
    """No per-claim stage ran → overall_consistent stays None → missing-
    evidence fail-safe override, even though detection found damage."""
    result, records = _assess(claim_dict, tmp_path, [FakeDetector()])
    assert result.recommendation == "review"
    assert any("missing evidence" in r for r in result.reasons)
    assert len(result.per_image) == 2
    assert result.per_image[0].detections[0].category == "Scratch"
    # Detections become evidence links tied to the named signal.
    assert result.evidence_links[0].signal == "damage_detected"
    assert records[0]["status"] == "ok"
    assert records[0]["audit_id"] == result.audit_id
    assert records[0]["assessment"]["recommendation"] == "review"


def test_stage_failure_fails_safe_and_audits(claim_dict, tmp_path):
    result, records = _assess(claim_dict, tmp_path, [RaisingStage()])
    assert result.recommendation == "review"
    assert any("component failure: detection" in r for r in result.reasons)
    assert records[0]["status"] == "stage_failed"
    assert records[0]["errors"]  # failure captured, run still audited


def test_precheck_missing_photos(claim_dict, tmp_path):
    claim_dict["photos"] = []
    result, records = _assess(claim_dict, tmp_path, [FakeDetector()])
    assert result.recommendation == "review"
    assert any("no photos submitted" in r for r in result.reasons)
    assert result.per_image == []  # stages skipped entirely
    assert records[0]["status"] == "precheck_failed"


def test_precheck_missing_file_and_form_field(claim_dict, tmp_path):
    claim_dict["photos"][0]["image_path"] = "/nonexistent/x.jpg"
    claim_dict["form"]["description"] = ""
    claim = Claim.from_dict(claim_dict)
    failures = run_prechecks(claim)
    assert any("photo not found" in f for f in failures)
    assert "form field missing: description" in failures


def test_severity_rollup_is_conservative(claim_dict, tmp_path):
    result, _ = _assess(
        claim_dict, tmp_path, [FakeSeverity(band="severe"), NullDetector()]
    )
    assert result.severity_band == "severe"
    assert rollup_severity([ImageFinding("a"), ImageFinding("b")]) is None
    assert (
        rollup_severity(
            [ImageFinding("a", severity_band="minor"), ImageFinding("b", severity_band="severe")]
        )
        == "severe"
    )


def test_consistency_defaults_to_undecided(claim_dict, tmp_path):
    result, _ = _assess(claim_dict, tmp_path, [NullDetector()])
    assert result.consistency.overall_consistent is None

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from insurance_pipeline.claim.consistency import (
    ConsistencyRequest,
    ConsistencyStage,
    build_request,
    deterministic_precheck,
    exif_timestamp_mismatch,
    normalize_damage_type,
)
from insurance_pipeline.claim.schema import (
    Claim,
    ClaimForm,
    ClaimPhoto,
    ConsistencyResult,
    PrecedentHit,
)
from insurance_pipeline.claim.stages import StageError


@dataclass
class FakeConsistencyClient:
    result: ConsistencyResult
    name: str = field(default="consistency", init=False)
    received: list = field(default_factory=list, init=False)

    def check(self, request: ConsistencyRequest) -> ConsistencyResult:
        self.received.append(request)
        return self.result


@dataclass
class RaisingConsistencyClient:
    name: str = field(default="consistency", init=False)

    def check(self, request: ConsistencyRequest) -> ConsistencyResult:
        raise RuntimeError("API down")


def _claim(photos=None, incident_date="2026-06-30"):
    return Claim(
        claim_id="c1",
        photos=photos or [ClaimPhoto(image_path="/a.jpg")],
        form=ClaimForm(
            policy_number="POL-1",
            incident_date=incident_date,
            location="Karachi",
            description="Scratch on the front door.",
        ),
    )


def test_normalize_damage_type():
    assert normalize_damage_type("Scratches") == "scratch"
    assert normalize_damage_type("Dent") == "dent"
    assert normalize_damage_type("  Cracks ") == "crack"


def test_exif_timestamp_mismatch_true_when_photo_after_incident():
    exif = {"DateTimeOriginal": "2026:07:05 10:00:00"}
    assert exif_timestamp_mismatch(exif, "2026-06-30") is True


def test_exif_timestamp_mismatch_false_when_photo_before_incident():
    exif = {"DateTimeOriginal": "2026:06:01 10:00:00"}
    assert exif_timestamp_mismatch(exif, "2026-06-30") is False


def test_exif_timestamp_mismatch_none_when_missing():
    assert exif_timestamp_mismatch(None, "2026-06-30") is None
    assert exif_timestamp_mismatch({}, "2026-06-30") is None
    assert exif_timestamp_mismatch({"DateTimeOriginal": "garbage"}, "2026-06-30") is None


def test_deterministic_precheck_flags_hard_mismatch():
    photo = ClaimPhoto(image_path="/a.jpg", exif={"DateTimeOriginal": "2026:07:05 00:00:00"})
    claim = _claim(photos=[photo])
    flags = deterministic_precheck(claim)
    assert flags["date_photo_0"] is False  # inverted: False means "does not agree"


def test_build_request_normalizes_and_dedupes_detected_types():
    from insurance_pipeline.ingestion.schema import Detection

    from insurance_pipeline.claim.schema import ImageFinding

    findings = [
        ImageFinding(
            image_path="/a.jpg",
            detections=[
                Detection([0, 0, 1, 1], "Scratches", "damage_type"),
                Detection([0, 0, 1, 1], "scratch", "damage_type"),
            ],
        )
    ]
    request = build_request(_claim(), findings)
    assert request.detected_damage_types == ["scratch"]


def test_consistency_stage_short_circuits_on_hard_date_mismatch():
    photo = ClaimPhoto(image_path="/a.jpg", exif={"DateTimeOriginal": "2026:07:05 00:00:00"})
    claim = _claim(photos=[photo])
    client = FakeConsistencyClient(result=ConsistencyResult(overall_consistent=True))
    stage = ConsistencyStage(client=client)

    result = stage.run(claim, [])

    assert result.overall_consistent is False
    assert client.received == []  # VLM never called — deterministic check was enough


def test_consistency_stage_calls_client_when_no_hard_mismatch():
    claim = _claim()
    fake_result = ConsistencyResult(
        agreement_flags={"damage_type": True}, rationale="matches", overall_consistent=True
    )
    client = FakeConsistencyClient(result=fake_result)
    stage = ConsistencyStage(client=client)

    result = stage.run(claim, [])

    assert result.overall_consistent is True
    assert result.agreement_flags["damage_type"] is True
    assert len(client.received) == 1


def test_consistency_stage_wraps_client_failure_as_stage_error():
    claim = _claim()
    stage = ConsistencyStage(client=RaisingConsistencyClient())
    with pytest.raises(StageError):
        stage.run(claim, [])


def test_consistency_stage_forwards_precedents_to_client():
    claim = _claim()
    client = FakeConsistencyClient(result=ConsistencyResult(overall_consistent=True))
    stage = ConsistencyStage(client=client)
    precedents = [
        PrecedentHit(
            matched_claim_id="old-1", similarity=0.9, final_decision="approved", rationale="similar"
        )
    ]

    stage.run(claim, [], precedents)

    assert client.received[0].precedents == precedents


def test_consistency_stage_defaults_to_no_precedents():
    claim = _claim()
    client = FakeConsistencyClient(result=ConsistencyResult(overall_consistent=True))
    stage = ConsistencyStage(client=client)

    stage.run(claim, [])

    assert client.received[0].precedents == []

from __future__ import annotations

from pathlib import Path

import pytest

from insurance_pipeline.claim.schema import ClaimPhoto
from insurance_pipeline.claim.stages import StageError
from insurance_pipeline.claim.tamper import (
    SIG_EXIF_DATETIME_INCONSISTENT,
    SIG_EXIF_MISSING,
    SIG_EXIF_SOFTWARE_EDITOR,
    SIG_EXIF_TIMESTAMP_INCIDENT_MISMATCH,
    SIG_JPEG_DOUBLE_COMPRESSION_SUSPECT,
    TamperStage,
    exif_datetime_inconsistent,
    exif_missing,
    exif_software_editor,
    exif_timestamp_incident_mismatch,
    jpeg_double_compression_suspect,
)

DUP_DATA = Path(__file__).parent / "fixtures" / "duplicate_data"
ORIGINAL = str(DUP_DATA / "original.jpg")


def test_exif_missing_true_for_none_and_empty():
    assert exif_missing(None) is True
    assert exif_missing({}) is True


def test_exif_missing_false_when_present():
    assert exif_missing({"Make": "Apple"}) is False


def test_exif_software_editor_detects_known_markers():
    assert exif_software_editor({"Software": "Adobe Photoshop 25.0"}) is True
    assert exif_software_editor({"Software": "GIMP 2.10"}) is True
    assert exif_software_editor({"ProcessingSoftware": "Stable Diffusion img2img"}) is True


def test_exif_software_editor_false_for_camera_firmware():
    assert exif_software_editor({"Software": "iOS 18.1"}) is False
    assert exif_software_editor(None) is False
    assert exif_software_editor({}) is False


def test_exif_timestamp_incident_mismatch_true_when_photo_after_incident():
    exif = {"DateTimeOriginal": "2026:07:05 10:00:00"}
    assert exif_timestamp_incident_mismatch(exif, "2026-06-30") is True


def test_exif_timestamp_incident_mismatch_false_when_before():
    exif = {"DateTimeOriginal": "2026:06:01 10:00:00"}
    assert exif_timestamp_incident_mismatch(exif, "2026-06-30") is False


def test_exif_timestamp_incident_mismatch_none_when_undecidable():
    assert exif_timestamp_incident_mismatch(None, "2026-06-30") is None
    assert exif_timestamp_incident_mismatch({}, "2026-06-30") is None
    assert exif_timestamp_incident_mismatch({"DateTimeOriginal": "garbage"}, "2026-06-30") is None


def test_exif_datetime_inconsistent_true_when_original_after_digitized():
    exif = {
        "DateTimeOriginal": "2026:06:15 10:00:00",
        "DateTimeDigitized": "2026:06:14 10:00:00",
    }
    assert exif_datetime_inconsistent(exif) is True


def test_exif_datetime_inconsistent_false_when_consistent_or_missing():
    exif = {
        "DateTimeOriginal": "2026:06:14 10:00:00",
        "DateTimeDigitized": "2026:06:14 10:00:00",
    }
    assert exif_datetime_inconsistent(exif) is False
    assert exif_datetime_inconsistent(None) is False
    assert exif_datetime_inconsistent({"DateTimeOriginal": "2026:06:14 10:00:00"}) is False


def test_jpeg_double_compression_suspect_false_on_normal_jpeg():
    assert jpeg_double_compression_suspect(ORIGINAL) is False


def test_jpeg_double_compression_suspect_false_on_nonexistent_file():
    assert jpeg_double_compression_suspect("/nonexistent/x.jpg") is False


def test_tamper_stage_missing_photo_raises():
    stage = TamperStage()
    with pytest.raises(StageError):
        stage.run(ClaimPhoto(image_path="/nonexistent/x.jpg"))


def test_tamper_stage_stripped_exif_flags_missing():
    stage = TamperStage()
    signals = stage.run(ClaimPhoto(image_path=ORIGINAL, exif=None))
    assert signals.tamper_signals == [SIG_EXIF_MISSING]


def test_tamper_stage_flags_software_editor():
    stage = TamperStage()
    photo = ClaimPhoto(image_path=ORIGINAL, exif={"Software": "Adobe Photoshop"})
    signals = stage.run(photo)
    assert SIG_EXIF_SOFTWARE_EDITOR in signals.tamper_signals


def test_tamper_stage_flags_incident_date_mismatch():
    stage = TamperStage(incident_date="2026-06-30")
    photo = ClaimPhoto(image_path=ORIGINAL, exif={"DateTimeOriginal": "2026:07:05 00:00:00"})
    signals = stage.run(photo)
    assert SIG_EXIF_TIMESTAMP_INCIDENT_MISMATCH in signals.tamper_signals


def test_tamper_stage_flags_datetime_inconsistency():
    stage = TamperStage()
    photo = ClaimPhoto(
        image_path=ORIGINAL,
        exif={
            "DateTimeOriginal": "2026:06:15 10:00:00",
            "DateTimeDigitized": "2026:06:14 10:00:00",
        },
    )
    signals = stage.run(photo)
    assert SIG_EXIF_DATETIME_INCONSISTENT in signals.tamper_signals


def test_tamper_stage_clean_exif_flags_nothing():
    stage = TamperStage(incident_date="2026-06-30")
    photo = ClaimPhoto(
        image_path=ORIGINAL,
        exif={
            "Software": "iOS 18.1",
            "DateTimeOriginal": "2026:06:15 10:00:00",
            "DateTimeDigitized": "2026:06:15 10:00:00",
        },
    )
    signals = stage.run(photo)
    assert signals.tamper_signals == []


def test_hard_tamper_signal_forces_review_even_when_everything_else_approves(claim_dict, tmp_path):
    """The fail-safe guarantee: a hard tamper signal must route to review no
    matter what any other stage/signal says (ARCHITECTURE §4.5, §6)."""
    from insurance_pipeline.claim import AuditLog, RoutingPolicy, assess
    from insurance_pipeline.claim.schema import Claim

    claim_dict["photos"][0]["exif"] = {"Software": "Adobe Photoshop 25.0"}
    claim = Claim.from_dict(claim_dict)
    audit = AuditLog(tmp_path / "audit.jsonl")

    result = assess(claim, [TamperStage()], [], RoutingPolicy(), audit)

    assert SIG_JPEG_DOUBLE_COMPRESSION_SUSPECT not in result.fraud_signals  # sanity: not this one
    assert SIG_EXIF_SOFTWARE_EDITOR in result.fraud_signals
    assert result.recommendation == "review"

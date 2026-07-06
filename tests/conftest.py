from __future__ import annotations

from pathlib import Path

import pytest

# The tiny hand-built dataset mirroring all three real on-disk layouts.
MINI_DATA = Path(__file__).parent / "fixtures" / "mini_data"

# The real dataset under the repo root (present in dev, absent in CI-without-data).
REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DATA = REPO_ROOT / "data"


@pytest.fixture
def mini_data() -> Path:
    return MINI_DATA


def make_claim_dict(mini_data: Path, **overrides) -> dict:
    """A minimal valid Claim dict whose photo paths point at real fixture images."""
    d = {
        "claim_id": "claim-test-001",
        "photos": [
            {"image_path": str(mini_data / "data3a" / "training" / "01-minor" / "m1.jpg")},
            {"image_path": str(mini_data / "archive (1)" / "test" / "unlabeled.jpg")},
        ],
        "form": {
            "policy_number": "POL-123",
            "incident_date": "2026-06-30",
            "location": "Karachi",
            "description": "Scratch on the front-left door after a parking incident.",
            "claimed_amount": 250.0,
            "vehicle_details": {"make": "Toyota", "model": "Corolla", "year": 2021},
            "damage_type_claimed": "scratch",
        },
        "documents": [
            {"doc_type": "repair_estimate", "text": "Repaint front-left door: $250."}
        ],
        "received_at": "2026-07-01T10:00:00+00:00",
    }
    d.update(overrides)
    return d


@pytest.fixture
def claim_dict(mini_data: Path) -> dict:
    return make_claim_dict(mini_data)

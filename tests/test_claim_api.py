import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from insurance_pipeline.claim.api import create_app  # noqa: E402


@pytest.fixture
def client(tmp_path):
    app = create_app(
        audit_log_path=str(tmp_path / "audit.jsonl"),
        duplicate_db_path=str(tmp_path / "duplicates.sqlite"),
        precedent_db_path=str(tmp_path / "precedents.sqlite"),
    )
    return TestClient(app)


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_list_stages(client):
    resp = client.get("/stages")
    assert resp.status_code == 200
    assert "tamper" in resp.json()["stages"]


def test_assess_claim(client, claim_dict):
    req = {
        "claim_id": claim_dict["claim_id"],
        "photo_paths": [p["image_path"] for p in claim_dict["photos"]],
        "form": claim_dict["form"],
        "documents": claim_dict["documents"],
        # Exclude consistency: a live OPENAI_API_KEY in the environment would
        # otherwise make this test hit a real, non-deterministic VLM call.
        "stages": ["tamper", "duplicate"],
    }
    resp = client.post("/claims/assess", json=req)
    assert resp.status_code == 200
    body = resp.json()
    assert body["recommendation"] == "review"
    assert body["policy_version"] == "v0-placeholder"


def test_assess_claim_bad_stage(client, claim_dict):
    req = {
        "claim_id": claim_dict["claim_id"],
        "photo_paths": [p["image_path"] for p in claim_dict["photos"]],
        "form": claim_dict["form"],
        "stages": ["not-a-real-stage"],
    }
    resp = client.post("/claims/assess", json=req)
    assert resp.status_code == 422


def test_assess_claim_upload(client, mini_data):
    img = mini_data / "archive (1)" / "test" / "unlabeled.jpg"
    with img.open("rb") as f:
        resp = client.post(
            "/claims/assess/upload",
            data={
                "claim_id": "upload-claim-1",
                "policy_number": "POL-999",
                "incident_date": "2026-06-30",
                "location": "Lahore",
                "description": "Dent on rear bumper.",
            },
            files={"photos": (img.name, f, "image/jpeg")},
        )
    assert resp.status_code == 200
    assert resp.json()["claim_id"] == "upload-claim-1"


def test_policy_show(client):
    resp = client.get("/policy")
    assert resp.status_code == 200
    assert resp.json()["version"] == "v0-placeholder"


def test_audit_roundtrip(client, claim_dict):
    req = {
        "claim_id": claim_dict["claim_id"],
        "photo_paths": [p["image_path"] for p in claim_dict["photos"]],
        "form": claim_dict["form"],
        "stages": ["tamper", "duplicate"],
    }
    assessed = client.post("/claims/assess", json=req).json()
    audit_id = assessed["audit_id"]

    resp = client.get(f"/audit/{audit_id}")
    assert resp.status_code == 200
    assert resp.json()["claim_id"] == claim_dict["claim_id"]

    resp = client.get("/audit", params={"n": 1})
    assert resp.status_code == 200
    assert len(resp.json()["records"]) == 1


def test_audit_show_missing(client):
    resp = client.get("/audit/does-not-exist")
    assert resp.status_code == 404

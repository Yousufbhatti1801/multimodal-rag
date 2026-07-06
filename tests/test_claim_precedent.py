from __future__ import annotations

from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
open_clip = pytest.importorskip("open_clip")

from insurance_pipeline.claim import AuditLog, RoutingPolicy, assess  # noqa: E402
from insurance_pipeline.claim.precedent import PrecedentStage, PrecedentStore  # noqa: E402
from insurance_pipeline.claim.schema import Claim, ClaimForm  # noqa: E402

pytestmark = pytest.mark.needs_torch

DUP_DATA = Path(__file__).parent / "fixtures" / "duplicate_data"
ORIGINAL = str(DUP_DATA / "original.jpg")
DISTINCT = str(DUP_DATA / "distinct.jpg")


@pytest.fixture
def store(tmp_path):
    s = PrecedentStore(tmp_path / "precedents.sqlite")
    yield s
    s.close()


def _claim(claim_id="new-claim", description="Scratch on the front door.", photos=None):
    return Claim(
        claim_id=claim_id,
        photos=photos or [],
        form=ClaimForm(
            policy_number="POL-1",
            incident_date="2026-06-30",
            location="Karachi",
            description=description,
        ),
    )


def test_empty_store_returns_no_hits(store):
    hits = store.search(claim_id="c1", form_text="a scratch on the door", image_paths=[])
    assert hits == []


def test_record_and_search_roundtrip(store):
    store.record(
        claim_id="old-1",
        form_text="Deep scratch across the front door panel.",
        damage_types=["scratch"],
        severity_band="minor",
        final_decision="approved",
        image_paths=[ORIGINAL],
    )
    hits = store.search(
        claim_id="new-1",
        form_text="Scratch on the front door.",
        image_paths=[ORIGINAL],
        k=3,
    )
    assert len(hits) == 1
    assert hits[0].matched_claim_id == "old-1"
    assert hits[0].final_decision == "approved"
    assert 0.0 <= hits[0].similarity <= 1.0


def test_self_claim_excluded_from_search(store):
    store.record(
        claim_id="claim-x",
        form_text="Scratch on the door.",
        damage_types=[],
        severity_band=None,
        final_decision="approved",
        image_paths=[ORIGINAL],
    )
    hits = store.search(claim_id="claim-x", form_text="Scratch on the door.", image_paths=[])
    assert hits == []


def test_search_respects_k_and_min_similarity(store):
    store.record(
        claim_id="old-1",
        form_text="Deep scratch across the front door panel.",
        damage_types=[],
        severity_band=None,
        final_decision="approved",
        image_paths=[],
    )
    store.record(
        claim_id="old-2",
        form_text="Total loss after a severe collision, engine destroyed.",
        damage_types=[],
        severity_band=None,
        final_decision="review",
        image_paths=[],
    )
    hits = store.search(
        claim_id="new-1",
        form_text="Scratch on the front door.",
        image_paths=[],
        k=1,
        min_similarity=0.0,
    )
    assert len(hits) == 1
    assert hits[0].matched_claim_id == "old-1"  # more textually similar


def test_stats_counts_claims(store):
    store.record(
        claim_id="old-1",
        form_text="text",
        damage_types=[],
        severity_band=None,
        final_decision="approved",
        image_paths=[],
    )
    assert store.stats() == {"claims": 1}


def test_precedent_stage_search_never_raises_on_bad_store(tmp_path):
    store = PrecedentStore(tmp_path / "p.sqlite")
    store.close()  # closed connection -> any query raises internally
    stage = PrecedentStage(store=store)
    hits = stage.search(_claim(), findings=[])
    assert hits == []


def test_empty_precedent_store_degrades_gracefully_in_orchestrator(claim_dict, tmp_path, store):
    """An empty precedent store must produce the same assessment as running
    with no precedent stage at all — retrieval finding nothing is not an
    error and must not perturb the rest of the pipeline (ARCHITECTURE §4.9)."""
    claim = Claim.from_dict(claim_dict)
    audit_a = AuditLog(tmp_path / "a.jsonl")
    audit_b = AuditLog(tmp_path / "b.jsonl")

    without_precedent = assess(claim, [], [], RoutingPolicy(), audit_a, precedent_stage=None)
    with_empty_store = assess(
        claim, [], [], RoutingPolicy(), audit_b, precedent_stage=PrecedentStage(store=store)
    )

    assert without_precedent.precedents == []
    assert with_empty_store.precedents == []
    assert without_precedent.recommendation == with_empty_store.recommendation
    assert without_precedent.reasons == with_empty_store.reasons

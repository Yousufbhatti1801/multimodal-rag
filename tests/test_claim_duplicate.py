from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("imagehash")

from insurance_pipeline.claim.duplicate import DuplicateIndex, DuplicateStage  # noqa: E402
from insurance_pipeline.claim.schema import ClaimPhoto  # noqa: E402
from insurance_pipeline.claim.stages import StageError  # noqa: E402

pytestmark = pytest.mark.needs_pillow

DUP_DATA = Path(__file__).parent / "fixtures" / "duplicate_data"
ORIGINAL = str(DUP_DATA / "original.jpg")
RECOMPRESSED = str(DUP_DATA / "recompressed.jpg")
DISTINCT = str(DUP_DATA / "distinct.jpg")


@pytest.fixture
def index(tmp_path):
    idx = DuplicateIndex(tmp_path / "dup.sqlite")
    yield idx
    idx.close()


def test_empty_index_returns_no_hits(index):
    hits = index.query(claim_id="claim-a", image_path=ORIGINAL)
    assert hits == []


def test_recompressed_photo_is_flagged_as_phash_hit(index):
    index.add(claim_id="claim-a", image_path=ORIGINAL)
    hits = index.query(claim_id="claim-b", image_path=RECOMPRESSED)
    assert any(h.method == "phash" and h.matched_claim_id == "claim-a" for h in hits)


def test_distinct_photo_is_not_flagged(index):
    index.add(claim_id="claim-a", image_path=ORIGINAL)
    hits = index.query(claim_id="claim-b", image_path=DISTINCT)
    assert hits == []


def test_self_claim_excluded(index):
    index.add(claim_id="claim-a", image_path=ORIGINAL)
    hits = index.query(claim_id="claim-a", image_path=RECOMPRESSED)
    assert hits == []  # same claim — never self-match


def test_known_source_hit_has_none_claim_id(index):
    index.add(claim_id=None, image_path=ORIGINAL)  # seeded known-source photo
    hits = index.query(claim_id="claim-b", image_path=RECOMPRESSED)
    assert any(h.matched_claim_id is None for h in hits)


def test_duplicate_stage_flags_hit(index):
    index.add(claim_id="claim-a", image_path=ORIGINAL)
    stage = DuplicateStage(index=index, claim_id="claim-b")
    signals = stage.run(ClaimPhoto(image_path=RECOMPRESSED))
    assert signals.duplicate_hits
    assert signals.duplicate_hits[0].matched_claim_id == "claim-a"


def test_duplicate_stage_missing_photo_raises(index):
    stage = DuplicateStage(index=index, claim_id="claim-b")
    with pytest.raises(StageError):
        stage.run(ClaimPhoto(image_path="/nonexistent/x.jpg"))


def test_stats_counts_images_and_distinct_claims(index):
    index.add(claim_id="claim-a", image_path=ORIGINAL)
    index.add(claim_id="claim-a", image_path=RECOMPRESSED)
    index.add(claim_id=None, image_path=DISTINCT)
    stats = index.stats()
    assert stats["images"] == 3
    assert stats["claims"] == 1

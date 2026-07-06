from __future__ import annotations

from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
open_clip = pytest.importorskip("open_clip")

from insurance_pipeline.claim.duplicate import DuplicateIndex  # noqa: E402

pytestmark = pytest.mark.needs_torch

DUP_DATA = Path(__file__).parent / "fixtures" / "duplicate_data"
ORIGINAL = str(DUP_DATA / "original.jpg")
RECOMPRESSED = str(DUP_DATA / "recompressed.jpg")
DISTINCT = str(DUP_DATA / "distinct.jpg")


@pytest.fixture
def index(tmp_path):
    idx = DuplicateIndex(tmp_path / "dup.sqlite")
    yield idx
    idx.close()


def test_embedding_roundtrip_and_query_ordering(index):
    index.add(claim_id="claim-a", image_path=ORIGINAL)
    index.add(claim_id="claim-c", image_path=DISTINCT)

    hits = index.query(
        claim_id="claim-b", image_path=RECOMPRESSED, phash_max_distance=0, embed_min_similarity=0.5
    )
    embedding_hits = [h for h in hits if h.method == "embedding"]
    assert embedding_hits
    assert embedding_hits[0].matched_claim_id == "claim-a"
    # The visually similar original should rank above the visually distinct image.
    similarities = {h.matched_claim_id: h.similarity for h in embedding_hits}
    if "claim-c" in similarities:
        assert similarities["claim-a"] > similarities["claim-c"]


def test_embedding_tier_alone_still_excludes_self_claim(index):
    index.add(claim_id="claim-a", image_path=ORIGINAL)
    hits = index.query(
        claim_id="claim-a", image_path=RECOMPRESSED, phash_max_distance=0, embed_min_similarity=0.5
    )
    assert hits == []

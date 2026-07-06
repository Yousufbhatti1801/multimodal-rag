"""Duplicate / photo-reuse detection (ARCHITECTURE §4.4): two independent
signals, both advisory — a duplicate hit means "review this", never "reject".

Two tiers:
- **pHash** (perceptual hash, Hamming distance): catches recompression/resize
  reuse of the *same* photo. Cheap, no ML dependency beyond Pillow+imagehash.
- **CLIP embedding cosine similarity** (open-clip ViT-B/32): catches visually
  near-duplicate photos that pHash misses (re-crop, different compression,
  minor edits).

Store: stdlib ``sqlite3`` (``stores/duplicates.sqlite``) — auditable, no new
service dependency. Keyed by ``claim_id`` so a claim's own photos never
self-match (the resubmission-detection point is *other* claims/known sources
reusing this photo, not a claim being compared against itself).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .schema import ClaimPhoto, DuplicateHit
from .stages import PerImageSignals, StageError

try:
    import imagehash
    from PIL import Image

    _PHASH_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by CI without the extra
    _PHASH_AVAILABLE = False

try:
    import numpy as np
    import open_clip
    import torch

    _EMBED_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by CI without the extra
    _EMBED_AVAILABLE = False

_CLIP_MODEL_NAME = "ViT-B-32-quickgelu"
_CLIP_PRETRAINED = "openai"


def phash_available() -> bool:
    return _PHASH_AVAILABLE


def embed_available() -> bool:
    return _EMBED_AVAILABLE


_SCHEMA = """
CREATE TABLE IF NOT EXISTS images (
    claim_id TEXT,
    image_path TEXT NOT NULL,
    phash TEXT,
    embedding BLOB
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_images_claim_path
    ON images (COALESCE(claim_id, ''), image_path);
"""


def _hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _cosine(a: "np.ndarray", b: "np.ndarray") -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0


class DuplicateIndex:
    """sqlite-backed store of (claim_id, image_path) -> (phash, embedding).

    ``known_source`` entries (seeded from the raw datasets — a photo lifted
    from a public dataset is itself a reuse signal) use ``claim_id=None`` on
    the returned hit, per :class:`~insurance_pipeline.claim.schema.DuplicateHit`.
    """

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def add(self, claim_id: Optional[str], image_path: str) -> None:
        phash = self._compute_phash(image_path) if _PHASH_AVAILABLE else None
        embedding = self._compute_embedding(image_path) if _EMBED_AVAILABLE else None
        blob = embedding.tobytes() if embedding is not None else None
        self._conn.execute(
            "INSERT OR REPLACE INTO images (claim_id, image_path, phash, embedding) "
            "VALUES (?, ?, ?, ?)",
            (claim_id, image_path, phash, blob),
        )
        self._conn.commit()

    def stats(self) -> dict[str, int]:
        (count,) = self._conn.execute("SELECT COUNT(*) FROM images").fetchone()
        (claims,) = self._conn.execute(
            "SELECT COUNT(DISTINCT claim_id) FROM images WHERE claim_id IS NOT NULL"
        ).fetchone()
        return {"images": count, "claims": claims}

    def query(
        self,
        claim_id: Optional[str],
        image_path: str,
        phash_max_distance: int = 8,
        embed_min_similarity: float = 0.95,
    ) -> list[DuplicateHit]:
        """Return hits against every *other* claim (or known-source) image —
        self-claim excluded so a claim's own photos never match each other."""
        hits: list[DuplicateHit] = []
        query_phash = self._compute_phash(image_path) if _PHASH_AVAILABLE else None
        query_embedding = self._compute_embedding(image_path) if _EMBED_AVAILABLE else None

        rows = self._conn.execute(
            "SELECT claim_id, image_path, phash, embedding FROM images"
        ).fetchall()

        seen_matches: set[tuple[Optional[str], str]] = set()
        for row_claim_id, row_image_path, row_phash, row_embedding in rows:
            # Self-claim exclusion: a claim's own photos never match each
            # other. known-source rows (claim_id is NULL) are never "self".
            if claim_id is not None and row_claim_id == claim_id:
                continue

            if query_phash is not None and row_phash is not None:
                distance = _hamming(query_phash, row_phash)
                if distance <= phash_max_distance:
                    key = (row_claim_id, row_image_path)
                    if key not in seen_matches:
                        seen_matches.add(key)
                        similarity = 1.0 - (distance / 64.0)
                        hits.append(DuplicateHit(row_claim_id, similarity, "phash"))

            if query_embedding is not None and row_embedding is not None:
                row_vec = np.frombuffer(row_embedding, dtype=np.float32)
                similarity = _cosine(query_embedding, row_vec)
                if similarity >= embed_min_similarity:
                    hits.append(DuplicateHit(row_claim_id, similarity, "embedding"))

        return hits

    # -- feature extraction -------------------------------------------------

    @staticmethod
    def _compute_phash(image_path: str) -> str:
        with Image.open(image_path) as img:
            return str(imagehash.phash(img.convert("RGB")))

    _clip_model = None
    _clip_preprocess = None

    @classmethod
    def _load_clip(cls):
        if cls._clip_model is None:
            model, _, preprocess = open_clip.create_model_and_transforms(
                _CLIP_MODEL_NAME, pretrained=_CLIP_PRETRAINED
            )
            model.eval()
            cls._clip_model = model
            cls._clip_preprocess = preprocess
        return cls._clip_model, cls._clip_preprocess

    @classmethod
    def _compute_embedding(cls, image_path: str) -> "np.ndarray":
        model, preprocess = cls._load_clip()
        with Image.open(image_path) as img:
            tensor = preprocess(img.convert("RGB")).unsqueeze(0)
        with torch.no_grad():
            features = model.encode_image(tensor)
            features = features / features.norm(dim=-1, keepdim=True)
        return features[0].numpy().astype("float32")


@dataclass
class DuplicateStage:
    """Per-image stage querying a :class:`DuplicateIndex`, then adding the
    photo to it (so within-batch reuse across a growing claim history is
    caught by later claims, not just future re-runs)."""

    index: DuplicateIndex
    claim_id: str
    phash_max_distance: int = 8
    embed_min_similarity: float = 0.95
    name: str = field(default="duplicate", init=False)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        path = Path(photo.image_path)
        if not path.is_file():
            raise StageError(self.name, f"photo not found: {path}")
        try:
            hits = self.index.query(
                self.claim_id,
                str(path),
                phash_max_distance=self.phash_max_distance,
                embed_min_similarity=self.embed_min_similarity,
            )
        except Exception as exc:  # noqa: BLE001 - any lookup failure fails safe
            raise StageError(self.name, f"duplicate lookup failed: {exc}") from exc
        return PerImageSignals(duplicate_hits=hits)

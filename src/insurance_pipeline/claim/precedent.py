"""Multimodal RAG: precedent retrieval (ARCHITECTURE §4.9).

Indexes historical, adjudicated claims (photos + form text + the human
adjuster's final decision) and, at assessment time, retrieves the k most
similar past claims as grounding context for the consistency VLM and a soft
signal for the decision layer. **Signal + context, never a verdict** — a
precedent can corroborate, but ``approve``/``reject`` still requires the
RoutingPolicy bar (SCOPE §6). Retrieval failure or an empty store degrades
gracefully to the non-RAG path — it never blocks or errors the claim.

Reuses the Phase 5 embedding infra (``duplicate.DuplicateIndex``'s CLIP
model): CLIP's joint image-text space lets one model retrieve by claim photo
*and* by form-description text. Store: stdlib ``sqlite3``
(``stores/precedents.sqlite``) — auditable, no new service dependency.

Human-decision feedback loop: the store only grows through
``insurance-claim precedent record`` — the one place a human adjuster's
final decision re-enters the system.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .duplicate import DuplicateIndex, embed_available
from .schema import Claim, ImageFinding, PrecedentHit

try:
    import numpy as np
    import open_clip
    import torch

    _TEXT_EMBED_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by CI without the extra
    _TEXT_EMBED_AVAILABLE = False

_SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    form_text TEXT NOT NULL,
    damage_types TEXT NOT NULL,   -- comma-joined, sorted
    severity_band TEXT,
    final_decision TEXT NOT NULL,
    decided_at TEXT,
    text_embedding BLOB,
    image_embedding BLOB          -- mean-pooled across the claim's photos
);
"""


def available() -> bool:
    return _TEXT_EMBED_AVAILABLE


def _cosine(a: "np.ndarray", b: "np.ndarray") -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0


def _text_embedding(text: str) -> "np.ndarray":
    model, _preprocess = DuplicateIndex._load_clip()
    tokenizer = open_clip.get_tokenizer("ViT-B-32-quickgelu")
    tokens = tokenizer([text])
    with torch.no_grad():
        features = model.encode_text(tokens)
        features = features / features.norm(dim=-1, keepdim=True)
    return features[0].numpy().astype("float32")


def _mean_image_embedding(image_paths: list[str]) -> Optional["np.ndarray"]:
    if not image_paths:
        return None
    vectors = [DuplicateIndex._compute_embedding(p) for p in image_paths]
    mean = np.mean(vectors, axis=0)
    norm = np.linalg.norm(mean)
    return (mean / norm).astype("float32") if norm else mean.astype("float32")


class PrecedentStore:
    """sqlite-backed store of adjudicated claims + their fused embeddings."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def record(
        self,
        claim_id: str,
        form_text: str,
        damage_types: list[str],
        severity_band: Optional[str],
        final_decision: str,
        image_paths: list[str],
        decided_at: str = "",
    ) -> None:
        """Add or update one adjudicated claim. This is the only write path —
        called by ``insurance-claim precedent record`` (human feedback loop)
        or the cold-start seeding script."""
        text_emb = _text_embedding(form_text) if _TEXT_EMBED_AVAILABLE else None
        image_emb = (
            _mean_image_embedding(image_paths)
            if (_TEXT_EMBED_AVAILABLE and embed_available())
            else None
        )
        self._conn.execute(
            "INSERT OR REPLACE INTO claims "
            "(claim_id, form_text, damage_types, severity_band, final_decision, "
            "decided_at, text_embedding, image_embedding) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                form_text,
                ",".join(sorted(damage_types)),
                severity_band,
                final_decision,
                decided_at,
                text_emb.tobytes() if text_emb is not None else None,
                image_emb.tobytes() if image_emb is not None else None,
            ),
        )
        self._conn.commit()

    def stats(self) -> dict[str, int]:
        (count,) = self._conn.execute("SELECT COUNT(*) FROM claims").fetchone()
        return {"claims": count}

    def search(
        self,
        claim_id: str,
        form_text: str,
        image_paths: list[str],
        k: int = 3,
        min_similarity: float = 0.0,
    ) -> list[PrecedentHit]:
        """Retrieve up to ``k`` precedents ranked by fused image+text
        similarity, excluding ``claim_id`` itself. Returns ``[]`` — never
        raises — if the store is empty or embeddings are unavailable
        (graceful degradation, ARCHITECTURE §4.9)."""
        if not _TEXT_EMBED_AVAILABLE:
            return []

        rows = self._conn.execute(
            "SELECT claim_id, final_decision, text_embedding, image_embedding FROM claims "
            "WHERE claim_id != ?",
            (claim_id,),
        ).fetchall()
        if not rows:
            return []

        query_text_emb = _text_embedding(form_text)
        query_image_emb = _mean_image_embedding(image_paths) if embed_available() else None

        scored: list[tuple[float, str, str]] = []
        for row_claim_id, final_decision, row_text_blob, row_image_blob in rows:
            text_sim = 0.0
            if row_text_blob is not None:
                text_sim = _cosine(query_text_emb, np.frombuffer(row_text_blob, dtype=np.float32))
            image_sim = 0.0
            if query_image_emb is not None and row_image_blob is not None:
                image_sim = _cosine(
                    query_image_emb, np.frombuffer(row_image_blob, dtype=np.float32)
                )
            # Fuse: average of the two modalities present; a modality absent
            # on either side simply doesn't contribute (no bogus 0 dilution
            # when e.g. no photos were supplied).
            parts = [s for s, present in ((text_sim, True), (image_sim, query_image_emb is not None and row_image_blob is not None)) if present]
            fused = sum(parts) / len(parts) if parts else 0.0
            scored.append((fused, row_claim_id, final_decision))

        scored.sort(key=lambda t: t[0], reverse=True)
        hits = []
        for similarity, matched_claim_id, final_decision in scored[:k]:
            if similarity < min_similarity:
                continue
            hits.append(
                PrecedentHit(
                    matched_claim_id=matched_claim_id,
                    similarity=similarity,
                    final_decision=final_decision,
                    rationale=f"similar claim text/photos, decided '{final_decision}'",
                )
            )
        return hits


@dataclass
class PrecedentStage:
    """Per-claim stage: retrieves precedents for the consistency VLM /
    decision layer. Never raises to the orchestrator — a lookup failure
    degrades to no precedents rather than failing the claim (this signal is
    pure upside context, not a required input)."""

    store: PrecedentStore
    k: int = 3
    min_similarity: float = 0.0
    name: str = field(default="precedent", init=False)

    def search(self, claim: Claim, findings: list[ImageFinding]) -> list[PrecedentHit]:
        try:
            return self.store.search(
                claim_id=claim.claim_id,
                form_text=claim.form.description,
                image_paths=[f.image_path for f in findings],
                k=self.k,
                min_similarity=self.min_similarity,
            )
        except Exception:  # noqa: BLE001 - context-only signal, never fails the claim
            return []


# -- cold-start seeding (ARCHITECTURE §4.9 risk: no real adjudicated history
# exists yet) ---------------------------------------------------------------

# A simple, explicitly-synthetic rule — NOT a business decision — used only
# to make retrieval/eval demos possible before real adjuster history exists.
_SYNTHETIC_DECISION_BY_SEVERITY = {
    "minor": "approved",
    "moderate": "review",
    "severe": "review",
}


def seed_synthetic_precedents(
    db_path: Path | str, data_root: Optional[Path | str] = None, limit: Optional[int] = None
) -> int:
    """Cold-start the precedent store from ``severity_folder`` samples, using
    a simple severity-band rule to fabricate a "final decision" — clearly
    synthetic data, not real adjuster history. Lets retrieval demos and the
    Phase 6 eval harness run before real adjudicated claims exist."""
    from insurance_pipeline.ingestion.config import resolve_data_root
    from insurance_pipeline.ingestion.loaders.severity import load_severity_folder

    store = PrecedentStore(db_path)
    root = resolve_data_root(data_root)
    count = 0
    for sample in load_severity_folder(root):
        band = sample.labels.severity
        decision = _SYNTHETIC_DECISION_BY_SEVERITY.get(band or "", "review")
        store.record(
            claim_id=f"synthetic/{sample.sample_id}",
            form_text=f"Vehicle exterior damage, {band or 'unknown'} severity (synthetic).",
            damage_types=[],
            severity_band=band,
            final_decision=decision,
            image_paths=[sample.image_path],
            decided_at="",
        )
        count += 1
        if limit is not None and count >= limit:
            break
    store.close()
    return count

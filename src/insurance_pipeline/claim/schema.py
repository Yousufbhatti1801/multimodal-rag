"""Data contracts for the claim-verification pipeline (ARCHITECTURE §3).

A :class:`Claim` is the per-bundle input the ingestion layer never modeled; a
:class:`ClaimAssessment` is the per-bundle output delivered to the adjuster.
``Detection`` is reused verbatim from ``insurance_pipeline.ingestion.schema`` —
no schema change to ingestion.

Nullability rule (ARCHITECTURE §3): ``None``/``[]`` means "unknown / not
applicable" and, where it concerns a decision-relevant signal, biases toward
**review** — the pipeline fails safe toward a human (SCOPE §6).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from insurance_pipeline.ingestion.schema import Detection


# --------------------------------------------------------------------------- #
# Input side: the claim bundle.
# --------------------------------------------------------------------------- #


@dataclass
class ClaimPhoto:
    """One submitted damage photo. Bridges to ingestion: each photo is fed to
    per-image perception the same way ingestion yields one sample per image."""

    image_path: str                          # absolute path on disk
    exif: Optional[dict[str, Any]] = None    # None if not extractable / stripped

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ClaimPhoto":
        return cls(image_path=d["image_path"], exif=d.get("exif"))


@dataclass
class ClaimForm:
    """Structured claim data (SCOPE §3.2)."""

    policy_number: str
    incident_date: str                       # ISO-8601
    location: str
    description: str                         # claimant's free-text account (English)
    claimed_amount: Optional[float] = None   # cross-check context only — never valuation
    vehicle_details: dict[str, Any] = field(default_factory=dict)
    damage_type_claimed: Optional[str] = None  # e.g. "dent"; None if unstated

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ClaimForm":
        return cls(
            policy_number=d["policy_number"],
            incident_date=d["incident_date"],
            location=d["location"],
            description=d["description"],
            claimed_amount=d.get("claimed_amount"),
            vehicle_details=dict(d.get("vehicle_details", {})),
            damage_type_claimed=d.get("damage_type_claimed"),
        )


@dataclass
class Document:
    """Supporting document, parsed as text context — not deeply interpreted in v1."""

    doc_type: str                            # "police_report" | "repair_estimate" | ...
    text: str

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Document":
        return cls(doc_type=d["doc_type"], text=d["text"])


@dataclass
class Claim:
    """The input bundle: N photos + form + optional documents."""

    claim_id: str
    photos: list[ClaimPhoto]                 # ≥1; enforced by pre-checks, not the schema
    form: ClaimForm
    documents: list[Document] = field(default_factory=list)
    received_at: str = ""                    # ISO-8601 timestamp

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Claim":
        return cls(
            claim_id=d["claim_id"],
            photos=[ClaimPhoto.from_dict(p) for p in d.get("photos", [])],
            form=ClaimForm.from_dict(d["form"]),
            documents=[Document.from_dict(x) for x in d.get("documents", [])],
            received_at=d.get("received_at", ""),
        )


# --------------------------------------------------------------------------- #
# Output side: the assessment delivered to the adjuster.
# --------------------------------------------------------------------------- #


@dataclass
class DuplicateHit:
    """One duplicate/reuse match — a signal, never a verdict."""

    matched_claim_id: Optional[str]          # None if matched a known-source index
    similarity: float
    method: str                              # "phash" | "embedding"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DuplicateHit":
        return cls(
            matched_claim_id=d.get("matched_claim_id"),
            similarity=float(d["similarity"]),
            method=d["method"],
        )


@dataclass
class EvidenceLink:
    """Image (+ optional box) backing one named signal/reason."""

    image_path: str
    bbox_xywh: Optional[list[float]]         # None for whole-image signals
    signal: str                              # which reason this evidence supports

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "EvidenceLink":
        bbox = d.get("bbox_xywh")
        return cls(
            image_path=d["image_path"],
            bbox_xywh=[float(x) for x in bbox] if bbox is not None else None,
            signal=d["signal"],
        )


@dataclass
class ConsistencyResult:
    """Cross-modal consistency outcome. ``overall_consistent is None`` means the
    check could not decide — which routes the claim to review (fail-safe)."""

    agreement_flags: dict[str, Optional[bool]] = field(default_factory=dict)
    rationale: str = ""
    overall_consistent: Optional[bool] = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ConsistencyResult":
        return cls(
            agreement_flags=dict(d.get("agreement_flags", {})),
            rationale=d.get("rationale", ""),
            overall_consistent=d.get("overall_consistent"),
        )

    @classmethod
    def undecided(cls, rationale: str) -> "ConsistencyResult":
        """The fail-safe default when no consistency stage ran or it failed."""
        return cls(agreement_flags={}, rationale=rationale, overall_consistent=None)


@dataclass
class ImageFinding:
    """Per-photo perception results, one per ClaimPhoto."""

    image_path: str
    detections: list[Detection] = field(default_factory=list)
    severity_band: Optional[str] = None      # minor | moderate | severe | None
    tamper_signals: list[str] = field(default_factory=list)   # names, not a verdict
    duplicate_hits: list[DuplicateHit] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ImageFinding":
        return cls(
            image_path=d["image_path"],
            detections=[Detection.from_dict(x) for x in d.get("detections", [])],
            severity_band=d.get("severity_band"),
            tamper_signals=list(d.get("tamper_signals", [])),
            duplicate_hits=[DuplicateHit.from_dict(x) for x in d.get("duplicate_hits", [])],
        )


@dataclass
class PrecedentHit:
    """One retrieved historical claim offered as grounding context — a signal
    the VLM/decision layer may consider, never a verdict (ARCHITECTURE §4.9).
    ``final_decision`` is the past adjuster's human decision, recorded via
    ``insurance-claim precedent record`` — the only place human decisions
    feed back into the system."""

    matched_claim_id: str
    similarity: float                        # fused image+text similarity, 0.0-1.0
    final_decision: str                      # the past claim's human-decided outcome
    rationale: str                           # one-line: why this precedent was retrieved

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PrecedentHit":
        return cls(
            matched_claim_id=d["matched_claim_id"],
            similarity=float(d["similarity"]),
            final_decision=d["final_decision"],
            rationale=d.get("rationale", ""),
        )


@dataclass
class ClaimAssessment:
    """The single output for a human adjuster: recommendation + confidence +
    human-readable reasons, each tied to a named signal with evidence attached."""

    claim_id: str
    audit_id: str                            # links to the append-only audit record
    policy_version: str                      # RoutingPolicy version applied
    per_image: list[ImageFinding]
    consistency: ConsistencyResult
    fraud_signals: list[str]                 # named hard/soft signals, claim-level
    severity_band: Optional[str]             # claim-level roll-up
    recommendation: str                      # "approve" | "review" | "reject"
    confidence: float                        # 0.0–1.0
    reasons: list[str]
    evidence_links: list[EvidenceLink] = field(default_factory=list)
    precedents: list[PrecedentHit] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ClaimAssessment":
        return cls(
            claim_id=d["claim_id"],
            audit_id=d["audit_id"],
            policy_version=d["policy_version"],
            per_image=[ImageFinding.from_dict(x) for x in d.get("per_image", [])],
            consistency=ConsistencyResult.from_dict(d.get("consistency", {})),
            fraud_signals=list(d.get("fraud_signals", [])),
            severity_band=d.get("severity_band"),
            recommendation=d["recommendation"],
            confidence=float(d["confidence"]),
            reasons=list(d.get("reasons", [])),
            evidence_links=[EvidenceLink.from_dict(x) for x in d.get("evidence_links", [])],
            precedents=[PrecedentHit.from_dict(x) for x in d.get("precedents", [])],
        )

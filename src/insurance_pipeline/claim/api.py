"""FastAPI HTTP surface for the claim-verification pipeline.

Thin presentation layer, same principle as ``cli.py``: every endpoint
delegates to the same functions the CLI calls (``orchestrator.assess``,
``config.build_stages``, ``duplicate.DuplicateIndex``, ``precedent.PrecedentStore``,
``policy.RoutingPolicy``, ``audit``) — no pipeline logic lives here. Requires
the ``api`` extra (``pip install -e ".[api]"``).

Run with::

    uvicorn insurance_pipeline.claim.api:app --reload

Uploaded photos are written to a temp directory per request (pre-checks and
per-image stages need real file paths on disk, same as the CLI's ``demo``
command) and cleaned up after the response is built.
"""
from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .audit import AuditLog, read_audit
from .config import STAGES, build_precedent_stage, build_stages, precedent_available
from .constants import STAGE_PRECEDENT
from .duplicate import DuplicateIndex
from .orchestrator import assess
from .policy import RoutingPolicy
from .precedent import PrecedentStore
from .schema import Claim, ClaimForm, ClaimPhoto, Document

DEFAULT_AUDIT_LOG = "audit_log.jsonl"
DEFAULT_DUPLICATE_DB = "stores/duplicates.sqlite"
DEFAULT_PRECEDENT_DB = "stores/precedents.sqlite"
_VALID_STAGE_NAMES = set(STAGES) | {STAGE_PRECEDENT}


# --------------------------------------------------------------------------- #
# Request/response models — HTTP-facing shapes only; the dataclasses in
# schema.py remain the single source of truth for the pipeline itself.
# --------------------------------------------------------------------------- #


class DocumentIn(BaseModel):
    doc_type: str
    text: str


class ClaimFormIn(BaseModel):
    policy_number: str
    incident_date: str
    location: str
    description: str
    claimed_amount: Optional[float] = None
    vehicle_details: dict = Field(default_factory=dict)
    damage_type_claimed: Optional[str] = None


class AssessRequest(BaseModel):
    """JSON claim submission — photos are local paths already on disk (server-
    side/batch use). For a browser upload flow, use ``POST /claims/assess/upload``."""

    claim_id: str
    photo_paths: list[str]
    form: ClaimFormIn
    documents: list[DocumentIn] = Field(default_factory=list)
    stages: Optional[list[str]] = None


class PrecedentRecordRequest(BaseModel):
    claim_id: str
    form_text: str
    decision: str
    damage_types: list[str] = Field(default_factory=list)
    severity_band: Optional[str] = None
    image_paths: list[str] = Field(default_factory=list)


def _validate_stage_names(stages: Optional[list[str]]) -> None:
    if stages is None:
        return
    bad = [s for s in stages if s not in _VALID_STAGE_NAMES]
    if bad:
        raise HTTPException(
            status_code=422,
            detail=f"unknown stage(s): {', '.join(bad)} "
            f"(choose from {', '.join(sorted(_VALID_STAGE_NAMES))})",
        )


def _load_policy(policy_path: Optional[str]) -> RoutingPolicy:
    if policy_path is not None:
        if not Path(policy_path).is_file():
            raise HTTPException(status_code=404, detail=f"policy file not found: {policy_path}")
        return RoutingPolicy.from_json(policy_path)
    default = Path("policies") / "v0-placeholder.json"
    if default.is_file():
        return RoutingPolicy.from_json(default)
    return RoutingPolicy()


def _run_assessment(
    claim: Claim,
    stages: Optional[list[str]],
    policy_path: Optional[str],
    audit_log_path: str,
) -> dict:
    policy = _load_policy(policy_path)
    want_precedent = stages is None or STAGE_PRECEDENT in stages
    registry_stages = [s for s in stages if s != STAGE_PRECEDENT] if stages is not None else None
    per_image, per_claim = build_stages(
        registry_stages, claim_id=claim.claim_id, incident_date=claim.form.incident_date
    )
    audit = AuditLog(audit_log_path)
    precedent_stage = (
        build_precedent_stage(k=policy.precedent_k, min_similarity=policy.precedent_min_similarity)
        if precedent_available() and want_precedent
        else None
    )
    result = assess(claim, per_image, per_claim, policy, audit, precedent_stage=precedent_stage)
    return result.to_dict()


def create_app(
    audit_log_path: str = DEFAULT_AUDIT_LOG,
    duplicate_db_path: str = DEFAULT_DUPLICATE_DB,
    precedent_db_path: str = DEFAULT_PRECEDENT_DB,
) -> FastAPI:
    """App factory (mirrors ``cli.build_parser``) — paths are configurable so
    tests can point at tmp files instead of the process-wide defaults."""

    app = FastAPI(
        title="Multimodal Insurance Claim Verification",
        description=(
            "Explainable approve/review/reject recommendations for exterior "
            "vehicle-damage claims. A human adjuster owns every final decision."
        ),
        version="1.0.0",
    )

    # -- health -------------------------------------------------------------
    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/stages")
    def list_stages() -> dict:
        return {
            "stages": {
                key: {"kind": spec.kind, "available": spec.available()}
                for key, spec in STAGES.items()
            }
            | {STAGE_PRECEDENT: {"kind": "per_claim_context", "available": precedent_available()}}
        }

    # -- assess ---------------------------------------------------------------
    @app.post("/claims/assess")
    def assess_claim(req: AssessRequest, policy: Optional[str] = None) -> dict:
        _validate_stage_names(req.stages)
        # Missing photos are left to the pipeline's own pre-checks (fail-safe
        # review), rather than 4xx-ing here — mirrors CLI behavior.
        claim = Claim(
            claim_id=req.claim_id,
            photos=[ClaimPhoto(image_path=p) for p in req.photo_paths],
            form=ClaimForm(
                policy_number=req.form.policy_number,
                incident_date=req.form.incident_date,
                location=req.form.location,
                description=req.form.description,
                claimed_amount=req.form.claimed_amount,
                vehicle_details=req.form.vehicle_details,
                damage_type_claimed=req.form.damage_type_claimed,
            ),
            documents=[Document(doc_type=d.doc_type, text=d.text) for d in req.documents],
            received_at=datetime.now(timezone.utc).isoformat(),
        )
        return _run_assessment(claim, req.stages, policy, audit_log_path)

    @app.post("/claims/assess/upload")
    async def assess_claim_upload(
        claim_id: str = Form(...),
        policy_number: str = Form(...),
        incident_date: str = Form(...),
        location: str = Form(...),
        description: str = Form(...),
        claimed_amount: Optional[float] = Form(None),
        damage_type_claimed: Optional[str] = Form(None),
        stages: Optional[str] = Form(None),
        policy: Optional[str] = Form(None),
        photos: list[UploadFile] = File(...),
    ) -> dict:
        """Browser-friendly multipart upload: photos as files, form fields as
        multipart fields. Uploaded photos are staged to a temp dir (per-image
        stages need real paths) and removed once the assessment is built."""
        stage_list = [s.strip() for s in stages.split(",") if s.strip()] if stages else None
        _validate_stage_names(stage_list)

        tmp_dir = Path(tempfile.mkdtemp(prefix=f"claim-{claim_id}-"))
        try:
            saved_paths: list[str] = []
            for photo in photos:
                dest = tmp_dir / (photo.filename or "upload.jpg")
                with dest.open("wb") as f:
                    shutil.copyfileobj(photo.file, f)
                saved_paths.append(str(dest))

            claim = Claim(
                claim_id=claim_id,
                photos=[ClaimPhoto(image_path=p) for p in saved_paths],
                form=ClaimForm(
                    policy_number=policy_number,
                    incident_date=incident_date,
                    location=location,
                    description=description,
                    claimed_amount=claimed_amount,
                    damage_type_claimed=damage_type_claimed,
                ),
                received_at=datetime.now(timezone.utc).isoformat(),
            )
            return _run_assessment(claim, stage_list, policy, audit_log_path)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    # -- duplicate index --------------------------------------------------------
    @app.post("/duplicate-index/entries")
    def duplicate_index_add(image_path: str, claim_id: Optional[str] = None) -> dict:
        if not Path(image_path).is_file():
            raise HTTPException(status_code=404, detail=f"image not found: {image_path}")
        index = DuplicateIndex(duplicate_db_path)
        try:
            index.add(claim_id=claim_id, image_path=str(Path(image_path).resolve()))
        finally:
            index.close()
        return {"added": image_path, "claim_id": claim_id}

    @app.get("/duplicate-index/stats")
    def duplicate_index_stats() -> dict:
        index = DuplicateIndex(duplicate_db_path)
        try:
            return index.stats()
        finally:
            index.close()

    # -- precedent store ----------------------------------------------------
    @app.post("/precedents")
    def precedent_record(req: PrecedentRecordRequest) -> dict:
        store = PrecedentStore(precedent_db_path)
        try:
            store.record(
                claim_id=req.claim_id,
                form_text=req.form_text,
                damage_types=req.damage_types,
                severity_band=req.severity_band,
                final_decision=req.decision,
                image_paths=req.image_paths,
                decided_at=datetime.now(timezone.utc).isoformat(),
            )
        finally:
            store.close()
        return {"recorded": req.claim_id, "decision": req.decision}

    @app.get("/precedents/search")
    def precedent_search(
        claim_id: str, form_text: str, image_paths: str = "", k: int = 3
    ) -> dict:
        """``image_paths`` is a comma-separated list (query params stay flat)."""
        store = PrecedentStore(precedent_db_path)
        try:
            paths = [p for p in image_paths.split(",") if p]
            hits = store.search(claim_id=claim_id, form_text=form_text, image_paths=paths, k=k)
        finally:
            store.close()
        return {"hits": [h.__dict__ for h in hits]}

    @app.get("/precedents/stats")
    def precedent_stats() -> dict:
        store = PrecedentStore(precedent_db_path)
        try:
            return store.stats()
        finally:
            store.close()

    # -- policy ---------------------------------------------------------------
    @app.get("/policy")
    def policy_show(policy: Optional[str] = None) -> dict:
        return _load_policy(policy).to_dict()

    # -- audit ------------------------------------------------------------------
    @app.get("/audit/{audit_id}")
    def audit_show(audit_id: str) -> dict:
        for record in read_audit(audit_log_path):
            if record["audit_id"] == audit_id:
                return record
        raise HTTPException(status_code=404, detail=f"audit_id {audit_id!r} not found")

    @app.get("/audit")
    def audit_tail(n: int = 5) -> dict:
        records = list(read_audit(audit_log_path))
        return {"records": records[-n:]}

    @app.exception_handler(FileNotFoundError)
    def _handle_missing_file(_request, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    return app


# Default app instance for ``uvicorn insurance_pipeline.claim.api:app``.
app = create_app()

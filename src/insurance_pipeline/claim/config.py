"""Stage registry and artifact-root resolution.

``STAGES`` is the single place that knows which pipeline stages exist, how to
build them, and whether their dependencies are installed — the claim-side
mirror of ``ingestion.config.SOURCES``. Adding a capability in a later phase
is one registry entry.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Union

from . import consistency_openai as _consistency_openai
from . import detect as _detect
from . import duplicate as _duplicate
from . import precedent as _precedent
from . import severity as _severity
from . import tamper as _tamper
from .constants import (
    STAGE_CONSISTENCY,
    STAGE_DETECTION,
    STAGE_DUPLICATE,
    STAGE_SEVERITY,
    STAGE_TAMPER,
)
from .consistency import ConsistencyStage
from .stages import NullDetector, PerClaimStage, PerImageStage

# Environment variable that overrides model-artifact discovery.
MODELS_ROOT_ENV = "INSURANCE_MODELS_ROOT"

PER_IMAGE = "per_image"
PER_CLAIM = "per_claim"

Stage = Union[PerImageStage, PerClaimStage]


def resolve_models_root(explicit: Optional[Path | str] = None) -> Path:
    """Resolve the ``models/`` directory (mirrors ``resolve_data_root``).

    Precedence: explicit arg > ``$INSURANCE_MODELS_ROOT`` > ``<cwd>/models``.
    """
    if explicit is not None:
        return Path(explicit)
    env = os.environ.get(MODELS_ROOT_ENV)
    if env:
        return Path(env)
    return Path.cwd() / "models"


def _always(_: object = None) -> bool:
    return True


@dataclass(frozen=True)
class StageContext:
    """The claim-specific context a factory may need at construction time.
    Most stages ignore most fields — e.g. DuplicateStage needs ``claim_id``
    (self-claim exclusion), TamperStage needs ``incident_date`` (EXIF-vs-
    incident check). Grouped in one object so adding a new need later isn't
    another positional-parameter change to every factory."""

    claim_id: Optional[str] = None
    incident_date: str = ""


_EMPTY_CONTEXT = StageContext()


@dataclass(frozen=True)
class StageSpec:
    """Describes one pipeline stage and how to build it."""

    key: str
    kind: str                          # PER_IMAGE | PER_CLAIM
    factory: Callable[[StageContext], Stage]
    # Probe for optional dependencies; unavailable stages are skipped by
    # default_stages() rather than erroring the whole pipeline.
    available: Callable[[], bool] = _always


def _detection_model_dir() -> Path:
    return resolve_models_root() / "detection-v1"


def _detection_available() -> bool:
    return _detect.available() and (_detection_model_dir() / "model_card.json").is_file()


def _build_detector(_ctx: StageContext = _EMPTY_CONTEXT) -> PerImageStage:
    # Re-checked at build time (not import time) so a checkpoint trained after
    # process start is picked up without a restart.
    if not _detection_available():
        return NullDetector()
    return _detect.DetectorStage(model_dir=_detection_model_dir())


def _severity_model_dir() -> Path:
    return resolve_models_root() / "severity-v1"


def _severity_available() -> bool:
    return _severity.available() and (_severity_model_dir() / "model_card.json").is_file()


def _build_severity(_ctx: StageContext = _EMPTY_CONTEXT) -> PerImageStage:
    return _severity.SeverityStage(model_dir=_severity_model_dir())


def _consistency_available() -> bool:
    if not _consistency_openai.available():
        return False
    from dotenv import load_dotenv

    load_dotenv()  # populate os.environ from .env if present, without overriding it
    return bool(os.environ.get("OPENAI_API_KEY"))


def _build_consistency(_ctx: StageContext = _EMPTY_CONTEXT) -> PerClaimStage:
    return ConsistencyStage(client=_consistency_openai.OpenAIConsistencyClient())


def _duplicate_store_path() -> Path:
    env = os.environ.get("INSURANCE_STORES_ROOT")
    root = Path(env) if env else Path.cwd() / "stores"
    return root / "duplicates.sqlite"


def _duplicate_available() -> bool:
    return _duplicate.phash_available() or _duplicate.embed_available()


def _build_duplicate(ctx: StageContext = _EMPTY_CONTEXT) -> PerImageStage:
    index = _duplicate.DuplicateIndex(_duplicate_store_path())
    return _duplicate.DuplicateStage(index=index, claim_id=ctx.claim_id or "")


def _build_tamper(ctx: StageContext = _EMPTY_CONTEXT) -> PerImageStage:
    return _tamper.TamperStage(incident_date=ctx.incident_date)


def precedent_store_path() -> Path:
    env = os.environ.get("INSURANCE_STORES_ROOT")
    root = Path(env) if env else Path.cwd() / "stores"
    return root / "precedents.sqlite"


def precedent_available() -> bool:
    return _precedent.available()


def build_precedent_stage(k: int = 3, min_similarity: float = 0.0) -> "_precedent.PrecedentStage":
    """Not part of the ``STAGES`` registry: :class:`PrecedentStage` exposes
    ``search()``, not ``run()`` (ARCHITECTURE §4.9) — it is a distinct kind
    of per-claim context, not a ``PerClaimStage``/``PerImageStage`` verdict
    stage — so it's built directly by callers (the CLI) and passed to
    ``assess()`` as its own parameter."""
    store = _precedent.PrecedentStore(precedent_store_path())
    return _precedent.PrecedentStage(store=store, k=k, min_similarity=min_similarity)


STAGES: dict[str, StageSpec] = {
    # Falls back to the dependency-free NullDetector unless both the `detection`
    # extra is installed and a trained checkpoint is present at models/detection-v1/.
    STAGE_DETECTION: StageSpec(
        STAGE_DETECTION, PER_IMAGE, _build_detector, available=_detection_available
    ),
    # No walking-skeleton fallback: absent means the severity slice of
    # PerImageSignals simply stays None (already the fail-safe default).
    STAGE_SEVERITY: StageSpec(
        STAGE_SEVERITY, PER_IMAGE, _build_severity, available=_severity_available
    ),
    # Needs both the `consistency` extra and a live OPENAI_API_KEY (.env or
    # environment); absent either, consistency stays undecided (fail-safe
    # default — ConsistencyResult.undecided()) rather than erroring the claim.
    STAGE_CONSISTENCY: StageSpec(
        STAGE_CONSISTENCY, PER_CLAIM, _build_consistency, available=_consistency_available
    ),
    # phash and embedding tiers are independently optional; the stage runs
    # with whichever tier(s) are installed and simply contributes fewer hits
    # if only one is present (degrades gracefully, never errors the claim).
    STAGE_DUPLICATE: StageSpec(
        STAGE_DUPLICATE, PER_IMAGE, _build_duplicate, available=_duplicate_available
    ),
    # Deterministic, dependency-free (stdlib + Pillow, already a core-adjacent
    # dep) — always available, unlike the ML-backed stages above.
    STAGE_TAMPER: StageSpec(STAGE_TAMPER, PER_IMAGE, _build_tamper),
}


def build_stages(
    keys: Optional[list[str]] = None,
    claim_id: Optional[str] = None,
    incident_date: str = "",
) -> tuple[list[PerImageStage], list[PerClaimStage]]:
    """Instantiate the requested (or all available) stages, split by kind.

    ``claim_id``/``incident_date`` are threaded to factories that need claim
    context at construction time (DuplicateStage, TamperStage); most stages
    ignore them. Unknown keys raise ``KeyError`` — callers (the CLI) validate
    against ``STAGES`` the same way ingestion validates ``--sources``.
    """
    ctx = StageContext(claim_id=claim_id, incident_date=incident_date)
    chosen = keys if keys is not None else [k for k, s in STAGES.items() if s.available()]
    per_image: list[PerImageStage] = []
    per_claim: list[PerClaimStage] = []
    for key in chosen:
        spec = STAGES[key]
        stage = spec.factory(ctx)
        if spec.kind == PER_IMAGE:
            per_image.append(stage)  # type: ignore[arg-type]
        else:
            per_claim.append(stage)  # type: ignore[arg-type]
    return per_image, per_claim

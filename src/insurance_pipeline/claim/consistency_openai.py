"""OpenAI vision backend for :class:`~insurance_pipeline.claim.consistency.ConsistencyClient`
(ARCHITECTURE §4.3 names ``claude-opus-4-8`` as the target provider; this is the
interim backend for the OpenAI key actually available today — see the
ARCHITECTURE.md errata note).

Guarded import: only usable with the ``consistency`` extra installed
(``pip install -e ".[consistency]"``).
"""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

from .consistency import CONSISTENCY_PROMPT_V1, CONSISTENCY_PROMPT_V2, ConsistencyRequest
from .schema import ConsistencyResult

try:
    from dotenv import load_dotenv
    from openai import OpenAI
    from PIL import Image
    from pydantic import BaseModel

    _DEPS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by CI without the extra
    _DEPS_AVAILABLE = False

    class BaseModel:  # type: ignore[no-redef]
        """Placeholder so the module-level schema classes below can still be
        defined without the `consistency` extra installed."""


def available() -> bool:
    return _DEPS_AVAILABLE


_MAX_LONG_EDGE = 1024  # downscale before base64 — cost control (ARCH §4.3)


class _AgreementFlag(BaseModel):
    value: Optional[bool]
    cited_photo_index: Optional[int] = None


class _ConsistencyResponse(BaseModel):
    damage_type: _AgreementFlag
    damage_location: _AgreementFlag
    severity_plausible: _AgreementFlag
    rationale: str
    overall_consistent: Optional[bool]


def _downscale_to_base64(path: Path) -> str:
    image = Image.open(path).convert("RGB")
    w, h = image.size
    long_edge = max(w, h)
    if long_edge > _MAX_LONG_EDGE:
        scale = _MAX_LONG_EDGE / long_edge
        image = image.resize((int(w * scale), int(h * scale)))
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _require_citation(flag: "_AgreementFlag", num_photos: int) -> Optional[bool]:
    """A ``true`` flag with no valid photo citation is demoted to ``None`` —
    hallucinated-agreement mitigation (module docstring)."""
    if flag.value is True:
        if flag.cited_photo_index is None or not (0 <= flag.cited_photo_index < num_photos):
            return None
    return flag.value


def _build_user_text(request: ConsistencyRequest) -> str:
    lines = [
        f"Policy: {request.policy_number}",
        f"Incident date: {request.incident_date}",
        f"Location: {request.location}",
        f"Claimant description: {request.description}",
        f"Claimed damage type: {request.damage_type_claimed or '(not stated)'}",
        f"Detector-observed damage types across photos: "
        f"{', '.join(request.detected_damage_types) or '(none detected)'}",
    ]
    for doc_type, text in request.documents:
        lines.append(f"Document ({doc_type}): {text}")
    if request.precedents:
        lines.append("Precedent (context only — do not cite as evidence):")
        for p in request.precedents:
            lines.append(
                f"  - similar past claim decided '{p.final_decision}' "
                f"(similarity {p.similarity:.2f}): {p.rationale}"
            )
    return "\n".join(lines)


@dataclass
class OpenAIConsistencyClient:
    """Structured-outputs vision client. The API key is loaded from
    ``$OPENAI_API_KEY`` via ``.env`` (never hardcoded, never logged)."""

    model: str = "gpt-4o-2024-08-06"
    prompt_version: Literal["v1"] = "v1"
    _client: object = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if not _DEPS_AVAILABLE:
            raise ImportError(
                "openai/python-dotenv/Pillow/pydantic not installed — "
                "pip install -e '.[consistency]'"
            )
        load_dotenv()
        self._client = OpenAI()  # reads OPENAI_API_KEY from the environment

    def check(self, request: ConsistencyRequest) -> ConsistencyResult:
        content: list[dict] = [{"type": "text", "text": _build_user_text(request)}]
        for path in request.image_paths:
            b64 = _downscale_to_base64(Path(path))
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                }
            )

        system_prompt = CONSISTENCY_PROMPT_V2 if request.precedents else CONSISTENCY_PROMPT_V1
        completion = self._client.beta.chat.completions.parse(  # type: ignore[attr-defined]
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            response_format=_ConsistencyResponse,
        )
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            raise ValueError("OpenAI returned no parsed structured output")

        num_photos = len(request.image_paths)
        agreement_flags = {
            "damage_type": _require_citation(parsed.damage_type, num_photos),
            "damage_location": _require_citation(parsed.damage_location, num_photos),
            "severity_plausible": _require_citation(parsed.severity_plausible, num_photos),
        }
        # If any flag was demoted to None for lack of citation, an
        # unconditional overall_consistent=True from the model would be
        # inconsistent with what we can actually stand behind — undecided.
        overall = parsed.overall_consistent
        if overall is True and any(v is None for v in agreement_flags.values()):
            overall = None

        return ConsistencyResult(
            agreement_flags=agreement_flags,
            rationale=parsed.rationale,
            overall_consistent=overall,
        )

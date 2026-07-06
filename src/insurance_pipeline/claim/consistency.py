"""Cross-modal consistency: does the photo evidence agree with the claimant's
form/description? (ARCHITECTURE §4.3).

Design split (ARCHITECTURE §4.3): deterministic checks run in plain code —
EXIF timestamp vs incident date, damage-type vocabulary normalization — and
only genuine judgment ("does the photo *show* what the form *says*") goes to
the VLM. ``ConsistencyClient`` is a provider-agnostic protocol so the
consistency stage can run against whichever provider has a live key; the
user has an OpenAI key today, so :class:`OpenAIConsistencyClient` is the
first backend. ARCHITECTURE.md names ``claude-opus-4-8`` as the target
provider — :class:`ClaudeConsistencyClient` is a documented stub for that
drop-in; swapping providers is a one-line change in ``claim/config.py``,
never a change to the orchestrator or the schema.

Hallucinated-agreement mitigation: the response schema requires every ``true``
agreement flag to cite a photo index; a citation-free ``true`` is demoted to
``None`` before it ever reaches the assessment. ``overall_consistent is None``
(undecidable, malformed output, or any API failure) routes to review — never
a guess (ARCHITECTURE §3, §7).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional, Protocol, runtime_checkable

from .schema import Claim, ConsistencyResult, ImageFinding, PrecedentHit
from .stages import StageError

CONSISTENCY_PROMPT_V1 = """\
You are assisting a human insurance adjuster by comparing vehicle-damage \
photos against the claimant's written account. You do not approve, reject, \
or recommend any outcome — you only report what the photos show and whether \
it agrees with the claimant's description.

For each agreement flag you set to true, you MUST cite the 0-based index of \
the photo that supports it. A flag with no citation will be discarded. If \
you cannot tell from the photos, set the flag to null (not false) — do not \
guess.

Flags to assess:
- damage_type: does at least one photo show the type of damage described?
- damage_location: does at least one photo show damage at the described \
location on the vehicle?
- severity_plausible: is the described severity plausible given what the \
photos show?

Photos are provided in order; refer to them by index (0, 1, 2, ...).
"""

CONSISTENCY_PROMPT_V2 = CONSISTENCY_PROMPT_V1 + """
You may also be given precedent: past claims a retrieval system judged \
similar, each with the human adjuster's final decision. Precedent is \
background context only — compare it against what you can actually see in \
*this* claim's photos, and cite this claim's own evidence for every flag. \
Never cite a precedent as evidence, and never let a precedent's past \
decision influence what you report about this claim.
"""


@dataclass
class ConsistencyRequest:
    """The provider-agnostic input to a consistency check: the claim's text
    fields, prior per-image detections (as context, not ground truth the VLM
    must defer to), and image paths in index order."""

    policy_number: str
    incident_date: str
    location: str
    description: str
    damage_type_claimed: Optional[str]
    claimed_amount: Optional[float]
    documents: list[tuple[str, str]]  # (doc_type, text)
    detected_damage_types: list[str]  # union across ImageFinding.detections
    image_paths: list[str]
    precedents: list[PrecedentHit] = field(default_factory=list)


@runtime_checkable
class ConsistencyClient(Protocol):
    """Provider-agnostic per-claim consistency check."""

    def check(self, request: ConsistencyRequest) -> ConsistencyResult: ...


def _parse_date(value: str) -> Optional[datetime]:
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y:%m:%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def exif_timestamp_mismatch(exif: Optional[dict[str, Any]], incident_date: str) -> Optional[bool]:
    """True if the photo's EXIF capture date is after the claimed incident
    date (a photo can't show damage from an incident that hasn't happened
    yet). None if either date is missing/unparseable — undecidable, not a
    mismatch (fail-safe: undecidable routes to review via overall_consistent,
    it does not silently pass as "no mismatch")."""
    if not exif:
        return None
    raw = exif.get("DateTimeOriginal") or exif.get("DateTime")
    if not raw:
        return None
    captured = _parse_date(str(raw))
    incident = _parse_date(incident_date)
    if captured is None or incident is None:
        return None
    return captured.date() > incident.date()


def normalize_damage_type(name: str) -> str:
    """Lowercase, singular-ish normalization so "Scratches" and "scratch"
    compare equal between the claimant's free text and detector categories."""
    n = name.strip().lower()
    if n.endswith("es"):
        n = n[:-2]
    elif n.endswith("s") and not n.endswith("ss"):
        n = n[:-1]
    return n


def build_request(
    claim: Claim, findings: list[ImageFinding], precedents: list[PrecedentHit] = []  # noqa: B006
) -> ConsistencyRequest:
    detected = sorted(
        {normalize_damage_type(d.category) for f in findings for d in f.detections}
    )
    return ConsistencyRequest(
        policy_number=claim.form.policy_number,
        incident_date=claim.form.incident_date,
        location=claim.form.location,
        description=claim.form.description,
        damage_type_claimed=claim.form.damage_type_claimed,
        claimed_amount=claim.form.claimed_amount,
        documents=[(d.doc_type, d.text) for d in claim.documents],
        detected_damage_types=detected,
        image_paths=[f.image_path for f in findings],
        precedents=list(precedents),
    )


def deterministic_precheck(claim: Claim) -> dict[str, Optional[bool]]:
    """EXIF-vs-incident-date check, run before any API call (ARCHITECTURE
    §4.3). One flag per photo index, keyed ``"date_photo_{i}"``."""
    flags: dict[str, Optional[bool]] = {}
    for i, photo in enumerate(claim.photos):
        mismatch = exif_timestamp_mismatch(photo.exif, claim.form.incident_date)
        flags[f"date_photo_{i}"] = None if mismatch is None else not mismatch
    return flags


@dataclass
class ConsistencyStage:
    """Per-claim stage wrapping a :class:`ConsistencyClient`. Any client
    exception or malformed response becomes :class:`StageError` — the
    orchestrator's fail-safe path, not a guessed result."""

    client: ConsistencyClient
    name: str = field(default="consistency", init=False)

    def run(
        self,
        claim: Claim,
        findings: list[ImageFinding],
        precedents: list[PrecedentHit] = [],  # noqa: B006 - Protocol method, never mutated
    ) -> ConsistencyResult:
        precheck_flags = deterministic_precheck(claim)
        if any(v is False for v in precheck_flags.values()):
            # A hard deterministic contradiction (photo dated after the
            # incident) short-circuits the VLM call entirely — no judgment
            # call is needed to know the claim needs review.
            return ConsistencyResult(
                agreement_flags=precheck_flags,
                rationale="deterministic pre-check: a photo's capture date is "
                "after the claimed incident date",
                overall_consistent=False,
            )

        request = build_request(claim, findings, precedents)
        try:
            result = self.client.check(request)
        except Exception as exc:  # noqa: BLE001 - any provider failure fails safe
            raise StageError(self.name, f"VLM call failed: {exc}") from exc

        merged_flags = {**precheck_flags, **result.agreement_flags}
        return ConsistencyResult(
            agreement_flags=merged_flags,
            rationale=result.rationale,
            overall_consistent=result.overall_consistent,
        )

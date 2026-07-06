"""Manipulation / tampering signals: EXIF heuristics only (ARCHITECTURE §4.5,
user-scoped v1). Deterministic, advisory — every signal here can only push a
claim toward review, never toward reject (fail-safe, SCOPE §6). An external
AIGC/edited-image detector is a documented follow-up, not built in v1 (§9.7).

Each function is a pure heuristic over ``ClaimPhoto.exif`` (or, for the JPEG
heuristic, the image bytes) — no network calls, no ML model, so the whole
stage is fast and dependency-free beyond the already-core Pillow usage.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .schema import ClaimPhoto
from .stages import PerImageSignals, StageError

# Named signals (ARCHITECTURE §4.5) — every reason ties back to one of these.
SIG_EXIF_MISSING = "exif_missing"
SIG_EXIF_SOFTWARE_EDITOR = "exif_software_editor"
SIG_EXIF_TIMESTAMP_INCIDENT_MISMATCH = "exif_timestamp_incident_mismatch"
SIG_EXIF_DATETIME_INCONSISTENT = "exif_datetime_inconsistent"
SIG_JPEG_DOUBLE_COMPRESSION_SUSPECT = "jpeg_double_compression_suspect"

# Substring match against EXIF Software/ProcessingSoftware tags — common
# editors and AI-image tools. Advisory only: legitimate re-encoding (e.g. a
# phone's own camera app) can also stamp a software tag; this alone never
# forces more than a soft signal.
_EDITOR_SOFTWARE_MARKERS = (
    "photoshop",
    "gimp",
    "lightroom",
    "affinity photo",
    "dall-e",
    "midjourney",
    "stable diffusion",
)


def _parse_exif_date(value: str) -> Optional[datetime]:
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def exif_missing(exif: Optional[dict[str, Any]]) -> bool:
    """No EXIF at all is common for screenshots, messaging-app re-saves, and
    stripped photos — advisory, not proof of tampering on its own."""
    return not exif


def exif_software_editor(exif: Optional[dict[str, Any]]) -> bool:
    if not exif:
        return False
    for key in ("Software", "ProcessingSoftware"):
        value = exif.get(key)
        if value and any(marker in str(value).lower() for marker in _EDITOR_SOFTWARE_MARKERS):
            return True
    return False


def exif_timestamp_incident_mismatch(
    exif: Optional[dict[str, Any]], incident_date: str
) -> Optional[bool]:
    """True if the photo's capture date is after the claimed incident date —
    a photo can't show damage from an incident that hasn't happened yet.
    None (undecidable) when either date is missing/unparseable; undecidable
    is not the same as "no mismatch"."""
    if not exif:
        return None
    raw = exif.get("DateTimeOriginal") or exif.get("DateTime")
    if not raw:
        return None
    captured = _parse_exif_date(str(raw))
    incident = _parse_exif_date(incident_date)
    if captured is None or incident is None:
        return None
    return captured.date() > incident.date()


def exif_datetime_inconsistent(exif: Optional[dict[str, Any]]) -> bool:
    """``DateTimeOriginal`` (when the shutter opened) should not postdate
    ``DateTimeDigitized`` (when the file was written) — a mismatch suggests
    the EXIF block was hand-edited or the file was reprocessed."""
    if not exif:
        return False
    original = exif.get("DateTimeOriginal")
    digitized = exif.get("DateTimeDigitized")
    if not original or not digitized:
        return False
    d_original = _parse_exif_date(str(original))
    d_digitized = _parse_exif_date(str(digitized))
    if d_original is None or d_digitized is None:
        return False
    return d_original > d_digitized


def jpeg_double_compression_suspect(image_path: Path | str) -> bool:
    """Heuristic: a JPEG with more than one distinct quantization table set
    embedded (Pillow exposes ``Image.quantization``) is consistent with the
    file having been re-encoded by an editor after the original capture —
    single-shot camera JPEGs normally carry the same luma/chroma table pair
    throughout. Weak signal (legitimate re-export can also do this); never
    a standalone basis for anything beyond review."""
    from PIL import Image

    try:
        with Image.open(image_path) as img:
            if img.format != "JPEG":
                return False
            tables = getattr(img, "quantization", None)
            if not tables:
                return False
            # More than the standard luma+chroma pair suggests multiple
            # encode passes with different quality settings baked in.
            return len(tables) > 2
    except Exception:
        return False


@dataclass
class TamperStage:
    """Per-image stage emitting named ``tamper_signals`` strings. Advisory
    only — the orchestrator's aggregation step is what can route a hard
    signal to review; this stage never itself blocks or fails the claim on
    a detected signal (fail-safe: signals, never verdicts, ARCHITECTURE §4.5)."""

    incident_date: str = ""
    name: str = field(default="tamper", init=False)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        path = Path(photo.image_path)
        if not path.is_file():
            raise StageError(self.name, f"photo not found: {path}")

        signals: list[str] = []
        if exif_missing(photo.exif):
            signals.append(SIG_EXIF_MISSING)
        if exif_software_editor(photo.exif):
            signals.append(SIG_EXIF_SOFTWARE_EDITOR)
        if exif_datetime_inconsistent(photo.exif):
            signals.append(SIG_EXIF_DATETIME_INCONSISTENT)
        if self.incident_date:
            mismatch = exif_timestamp_incident_mismatch(photo.exif, self.incident_date)
            if mismatch:
                signals.append(SIG_EXIF_TIMESTAMP_INCIDENT_MISMATCH)
        if jpeg_double_compression_suspect(path):
            signals.append(SIG_JPEG_DOUBLE_COMPRESSION_SUSPECT)

        return PerImageSignals(tamper_signals=signals)

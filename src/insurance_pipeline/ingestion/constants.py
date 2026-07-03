"""Shared constants for data ingestion.

Pure literals only — this module imports nothing from the package so it can be
safely imported everywhere without cycles.
"""
from __future__ import annotations

from typing import Final

# --------------------------------------------------------------------------- #
# Canonical split names. On-disk names ("valid", "training", ...) are mapped to
# these in the source registry (see config.SOURCES).
# --------------------------------------------------------------------------- #
TRAIN: Final = "train"
VAL: Final = "val"
TEST: Final = "test"

# Severity ImageFolder directory name -> canonical band.
SEVERITY_MAP: Final[dict[str, str]] = {
    "01-minor": "minor",
    "02-moderate": "moderate",
    "03-severe": "severe",
}

# Image file extensions recognized when scanning ImageFolder / loose pools.
IMAGE_EXTS: Final[frozenset[str]] = frozenset(
    {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
)

# --------------------------------------------------------------------------- #
# Category domains — what a detection's `category` string *means*. This keeps a
# damage-type box from being confused with a part box when one image carries
# both (VehiDE images do). This taxonomy is the single source of truth every
# downstream detection/severity head keys off; do not stringly-type it elsewhere.
# --------------------------------------------------------------------------- #
DOMAIN_DAMAGE_TYPE: Final = "damage_type"   # Roboflow: Dent / Scratch / ...
DOMAIN_PART: Final = "part"                 # VehiDE: door / hood / bumper / ...
DOMAIN_DAMAGE: Final = "damage"             # VehiDE: single generic "damage" class

# Domains that count as "there is damage present" for image-level has_damage.
DAMAGE_DOMAINS: Final[frozenset[str]] = frozenset({DOMAIN_DAMAGE_TYPE, DOMAIN_DAMAGE})

# Source keys.
SOURCE_ROBOFLOW: Final = "roboflow_coco"
SOURCE_VEHIDE: Final = "vehide_archive"
SOURCE_SEVERITY: Final = "severity_folder"

"""The unified record schema shared across all ingestion sources.

Every image, regardless of its raw on-disk layout, becomes exactly one
:class:`UnifiedSample`. Downstream stages depend only on this schema.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass
class Detection:
    """One localized annotation (bbox in COCO xywh, pixel coords)."""

    bbox_xywh: list[float]
    category: str
    # What the category means, so a damage box is never confused with a part box.
    # One of constants.DOMAIN_* ("damage_type" | "part" | "damage").
    category_domain: str
    area: Optional[float] = None
    iscrowd: int = 0
    has_segmentation: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Detection":
        return cls(
            bbox_xywh=[float(x) for x in d["bbox_xywh"]],
            category=d["category"],
            category_domain=d["category_domain"],
            area=d.get("area"),
            iscrowd=d.get("iscrowd", 0),
            has_segmentation=d.get("has_segmentation", False),
        )


@dataclass
class TaskLabels:
    """Image-level labels aggregated from annotations / folder membership."""

    has_damage: Optional[bool] = None       # None = unknown (unlabeled)
    severity: Optional[str] = None          # minor | moderate | severe
    damage_types: list[str] = field(default_factory=list)   # distinct, sorted
    parts: list[str] = field(default_factory=list)          # distinct, sorted

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TaskLabels":
        return cls(
            has_damage=d.get("has_damage"),
            severity=d.get("severity"),
            damage_types=list(d.get("damage_types", [])),
            parts=list(d.get("parts", [])),
        )


@dataclass
class UnifiedSample:
    sample_id: str                 # globally unique: "<source>/<split>/<file>"
    source: str                    # roboflow_coco | vehide_archive | severity_folder
    split: str                     # train | val | test
    image_path: str                # absolute path on disk
    width: Optional[int]
    height: Optional[int]
    labels: TaskLabels
    detections: list[Detection] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "UnifiedSample":
        return cls(
            sample_id=d["sample_id"],
            source=d["source"],
            split=d["split"],
            image_path=d["image_path"],
            width=d.get("width"),
            height=d.get("height"),
            labels=TaskLabels.from_dict(d.get("labels", {})),
            detections=[Detection.from_dict(x) for x in d.get("detections", [])],
            provenance=dict(d.get("provenance", {})),
        )

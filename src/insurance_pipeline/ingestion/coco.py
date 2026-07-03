"""COCO-format helpers shared by the Roboflow and VehiDE loaders."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_coco(path: Path) -> dict[str, Any]:
    with path.open() as f:
        return json.load(f)


def category_map(coco: dict[str, Any]) -> dict[int, str]:
    """id -> name, skipping placeholder supercategory rows (supercategory 'none').

    Roboflow exports a root "car-damages" umbrella row with ``supercategory: "none"``
    that no annotation ever references; dropping it keeps the class space clean.
    """
    out: dict[int, str] = {}
    for c in coco.get("categories", []):
        if c.get("supercategory") == "none":
            continue
        out[c["id"]] = c["name"]
    return out


def index_annotations(coco: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
    """Group annotations by their image_id."""
    by_img: dict[int, list[dict[str, Any]]] = {}
    for a in coco.get("annotations", []):
        by_img.setdefault(a["image_id"], []).append(a)
    return by_img


def seg_present(ann: dict[str, Any]) -> bool:
    """True if the annotation carries a non-empty segmentation polygon."""
    seg = ann.get("segmentation")
    return bool(seg) and seg != [] and seg != [[]]

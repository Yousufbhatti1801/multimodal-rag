"""Loader 1: Roboflow COCO — damage-type object detection (8 classes)."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..coco import category_map, index_annotations, load_coco, seg_present
from ..constants import DOMAIN_DAMAGE_TYPE, TEST, TRAIN, VAL
from ..schema import Detection, TaskLabels, UnifiedSample

FOLDER = "Car Damages Kaggle.v1i.coco"
# On-disk split dir -> canonical split.
_SPLITS = (("train", TRAIN), ("valid", VAL), ("test", TEST))


def load_roboflow_coco(data_root: Path) -> Iterator[UnifiedSample]:
    base = data_root / FOLDER
    for split_dir, split in _SPLITS:
        ann_path = base / split_dir / "_annotations.coco.json"
        if not ann_path.exists():
            continue
        coco = load_coco(ann_path)
        cats = category_map(coco)
        by_img = index_annotations(coco)
        for img in coco.get("images", []):
            anns = by_img.get(img["id"], [])
            dets = [
                Detection(
                    bbox_xywh=[float(x) for x in a["bbox"]],
                    category=cats.get(a["category_id"], f"cat_{a['category_id']}"),
                    category_domain=DOMAIN_DAMAGE_TYPE,
                    area=a.get("area"),
                    iscrowd=a.get("iscrowd", 0),
                    has_segmentation=seg_present(a),
                )
                for a in anns
            ]
            dtypes = sorted({d.category for d in dets})
            img_path = base / split_dir / img["file_name"]
            yield UnifiedSample(
                sample_id=f"roboflow_coco/{split}/{img['file_name']}",
                source="roboflow_coco",
                split=split,
                image_path=str(img_path),
                width=img.get("width"),
                height=img.get("height"),
                labels=TaskLabels(
                    has_damage=len(dets) > 0,
                    damage_types=dtypes,
                ),
                detections=dets,
                provenance={"coco_image_id": img["id"], "annotation_file": ann_path.name},
            )

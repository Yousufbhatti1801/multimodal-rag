"""Loader 2: VehiDE archive — damage + part detection.

Two COCO files per split describe the *same* images from two angles: a single-class
"damage" file and a multi-class "part" file. They are merged by ``file_name`` so both
annotation sets land on one :class:`UnifiedSample`. The ``test/`` folder holds
unlabeled images, emitted with ``has_damage=None``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..coco import category_map, index_annotations, load_coco, seg_present
from ..constants import (
    DAMAGE_DOMAINS,
    DOMAIN_DAMAGE,
    DOMAIN_PART,
    IMAGE_EXTS,
    TEST,
    TRAIN,
    VAL,
)
from ..schema import Detection, TaskLabels, UnifiedSample

FOLDER = "archive (1)"


def _load_split(base: Path, split_dir: str, split: str) -> dict[str, UnifiedSample]:
    """Merge the single-class 'damage' COCO and the multi-class 'part' COCO,
    keyed by file_name so both annotation sets land on the same image record."""
    stem = "train" if split == TRAIN else "val"
    dmg_path = base / split_dir / f"COCO_{stem}_annos.json"
    mul_path = base / split_dir / f"COCO_mul_{stem}_annos.json"

    samples: dict[str, UnifiedSample] = {}

    def ingest(path: Path, domain: str) -> None:
        if not path.exists():
            return
        coco = load_coco(path)
        cats = category_map(coco)
        by_img = index_annotations(coco)
        for img in coco.get("images", []):
            fn = img["file_name"]
            s = samples.get(fn)
            if s is None:
                s = UnifiedSample(
                    sample_id=f"vehide_archive/{split}/{fn}",
                    source="vehide_archive",
                    split=split,
                    image_path=str(base / split_dir / fn),
                    width=img.get("width"),
                    height=img.get("height"),
                    labels=TaskLabels(has_damage=False),
                    detections=[],
                    provenance={"annotation_files": []},
                )
                samples[fn] = s
            s.provenance["annotation_files"].append(path.name)
            for a in by_img.get(img["id"], []):
                s.detections.append(
                    Detection(
                        bbox_xywh=[float(x) for x in a["bbox"]],
                        category=cats.get(a["category_id"], f"cat_{a['category_id']}"),
                        category_domain=domain,
                        area=a.get("area"),
                        iscrowd=a.get("iscrowd", 0),
                        has_segmentation=seg_present(a),
                    )
                )

    ingest(dmg_path, DOMAIN_DAMAGE)   # single "damage" class
    ingest(mul_path, DOMAIN_PART)     # headlamp / bumpers / door / hood

    # Finalize image-level labels.
    for s in samples.values():
        s.labels.has_damage = any(d.category_domain in DAMAGE_DOMAINS for d in s.detections)
        s.labels.parts = sorted(
            {d.category for d in s.detections if d.category_domain == DOMAIN_PART}
        )
    return samples


def load_vehide_archive(data_root: Path) -> Iterator[UnifiedSample]:
    base = data_root / FOLDER
    for split_dir, split in (("train", TRAIN), ("val", VAL)):
        yield from _load_split(base, split_dir, split).values()

    # test/ holds images with no annotations -> emit as unlabeled samples.
    test_dir = base / "test"
    if test_dir.is_dir():
        for p in sorted(test_dir.iterdir()):
            if p.suffix.lower() in IMAGE_EXTS:
                yield UnifiedSample(
                    sample_id=f"vehide_archive/{TEST}/{p.name}",
                    source="vehide_archive",
                    split=TEST,
                    image_path=str(p),
                    width=None,
                    height=None,
                    labels=TaskLabels(has_damage=None),   # unknown
                    detections=[],
                    provenance={"annotation_files": [], "note": "unlabeled test image"},
                )

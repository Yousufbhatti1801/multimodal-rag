"""Loader 3: data3a severity ImageFolder — the only source with a severity label.

torchvision ImageFolder layout: ``training/`` and ``validation/``, each with
``01-minor/``, ``02-moderate/``, ``03-severe/``. Image-level label only; no boxes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..constants import IMAGE_EXTS, SEVERITY_MAP, TRAIN, VAL
from ..imaging import image_size
from ..schema import TaskLabels, UnifiedSample

FOLDER = "data3a"
# On-disk split dir -> canonical split. (No test split for this source.)
_SPLITS = (("training", TRAIN), ("validation", VAL))


def load_severity_folder(data_root: Path, read_sizes: bool = False) -> Iterator[UnifiedSample]:
    base = data_root / FOLDER
    for split_dir, split in _SPLITS:
        split_path = base / split_dir
        if not split_path.is_dir():
            continue
        for cls_dir in sorted(split_path.iterdir()):
            if not cls_dir.is_dir():
                continue
            severity = SEVERITY_MAP.get(cls_dir.name, cls_dir.name)
            for p in sorted(cls_dir.iterdir()):
                if p.suffix.lower() not in IMAGE_EXTS:
                    continue
                w, h = image_size(p) if read_sizes else (None, None)
                yield UnifiedSample(
                    sample_id=f"severity_folder/{split}/{cls_dir.name}/{p.name}",
                    source="severity_folder",
                    split=split,
                    image_path=str(p),
                    width=w,
                    height=h,
                    labels=TaskLabels(has_damage=True, severity=severity),
                    detections=[],
                    provenance={"class_dir": cls_dir.name},
                )

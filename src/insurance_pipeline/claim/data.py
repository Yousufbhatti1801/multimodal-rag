"""Provenance-aware dataset assembly for training on ingestion manifests.

Roboflow images are augmented 3x per source photo (rotation/brightness). A naive
random split over the manifest leaks: two augmented copies of the same source photo
can land on opposite sides of a train/eval split, letting the model "see" a
near-duplicate of an eval image during training. :func:`split_by_provenance` groups
samples by their *original* source-photo name so splits are drawn along those group
boundaries instead.

``UnifiedSample.provenance`` (see ``ingestion.schema``) only carries
``coco_image_id``/``annotation_file`` for the roboflow source — the original file's
name (raw COCO ``images[].extra.name``) is not threaded through by
``ingestion.loaders.roboflow``. Per this pipeline's constraint of never modifying
``insurance_pipeline.ingestion``, that field is recovered here by re-reading the raw
COCO JSON directly (found via each sample's ``annotation_file`` + ``image_path``).
"""
from __future__ import annotations

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from insurance_pipeline.ingestion.constants import SOURCE_ROBOFLOW
from insurance_pipeline.ingestion.schema import UnifiedSample

from .constants import SEVERITY_BANDS

try:
    import torch
    from PIL import Image
    from torch.utils.data import Dataset
    from torchvision.transforms import v2 as transforms_v2
    from torchvision.transforms.functional import to_tensor

    _TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by CI without the extra
    _TORCH_AVAILABLE = False

    class Dataset:  # type: ignore[no-redef]
        """Placeholder base so DetectionDataset can still be imported/typed
        without the `detection` extra; instantiating it raises."""


@lru_cache(maxsize=None)
def _source_name_map(ann_path: Path) -> dict[str, str]:
    """file_name -> raw COCO ``extra.name`` (the pre-augmentation source photo).

    Cached per annotation file: a manifest has one file per split but many
    samples referencing it, and this file can be tens of MB.
    """
    with ann_path.open() as f:
        coco = json.load(f)
    out = {}
    for img in coco.get("images", []):
        name = img.get("extra", {}).get("name")
        out[img["file_name"]] = name if name else img["file_name"]
    return out


def provenance_key(sample: UnifiedSample) -> str:
    """The original source-photo identity a sample's augmented copies share.

    Non-roboflow samples have no augmentation step, so each is its own group
    (keyed by its own sample_id).
    """
    if sample.source != SOURCE_ROBOFLOW:
        return sample.sample_id

    ann_file = sample.provenance.get("annotation_file")
    if not ann_file:
        return sample.sample_id
    ann_path = Path(sample.image_path).parent / ann_file
    if not ann_path.is_file():
        return sample.sample_id

    names = _source_name_map(ann_path)
    file_name = Path(sample.image_path).name
    return f"{sample.source}/{sample.split}/{names.get(file_name, file_name)}"


def split_by_provenance(
    samples: Iterable[UnifiedSample],
) -> dict[str, list[UnifiedSample]]:
    """Group samples by :func:`provenance_key`.

    Each returned group holds every augmented copy of one source photo (or a
    single non-augmented sample). Use these groups — never individual samples —
    as the atomic unit when drawing a further train/eval split, so augmented
    copies of one photo never straddle the split boundary.
    """
    groups: dict[str, list[UnifiedSample]] = defaultdict(list)
    for sample in samples:
        groups[provenance_key(sample)].append(sample)
    return dict(groups)


def build_category_mapping(samples: Iterable[UnifiedSample]) -> dict[str, int]:
    """Damage-type category name -> stable 1..N label id (0 is background,
    reserved by torchvision's detection models). Sorted for determinism so the
    same manifest always yields the same id assignment across runs."""
    names: set[str] = set()
    for sample in samples:
        for det in sample.detections:
            names.add(det.category)
    return {name: idx + 1 for idx, name in enumerate(sorted(names))}


class DetectionDataset(Dataset):
    """Adapts a list of roboflow :class:`UnifiedSample` records (already
    provenance-split — see :func:`split_by_provenance`) to a torchvision
    detection ``Dataset``: ``(image_tensor, target_dict)`` pairs."""

    def __init__(self, samples: list[UnifiedSample], category_to_id: dict[str, int]) -> None:
        if not _TORCH_AVAILABLE:
            raise ImportError("torch/torchvision not installed — pip install -e '.[detection]'")
        self.samples = samples
        self.category_to_id = category_to_id

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> tuple[Any, dict[str, Any]]:
        sample = self.samples[idx]
        image = Image.open(sample.image_path).convert("RGB")
        tensor = to_tensor(image)

        boxes, labels, areas, iscrowd = [], [], [], []
        for det in sample.detections:
            x, y, w, h = det.bbox_xywh
            if w <= 0 or h <= 0:
                continue
            boxes.append([x, y, x + w, y + h])
            labels.append(self.category_to_id[det.category])
            areas.append(det.area if det.area is not None else w * h)
            iscrowd.append(det.iscrowd)

        target = {
            "boxes": torch.tensor(boxes, dtype=torch.float32).reshape(-1, 4),
            "labels": torch.tensor(labels, dtype=torch.int64),
            "image_id": torch.tensor([idx]),
            "area": torch.tensor(areas, dtype=torch.float32),
            "iscrowd": torch.tensor(iscrowd, dtype=torch.int64),
        }
        return tensor, target


class SeverityDataset(Dataset):
    """Adapts ``severity_folder`` :class:`UnifiedSample` records to
    ``(image_tensor, label_id)`` pairs, 3-way severity classification.
    ``augment=True`` applies flip/color-jitter (train split only)."""

    def __init__(self, samples: list[UnifiedSample], augment: bool = False) -> None:
        if not _TORCH_AVAILABLE:
            raise ImportError("torch/torchvision not installed — pip install -e '.[detection]'")
        self.samples = samples
        self._transform = (
            transforms_v2.Compose(
                [
                    transforms_v2.RandomHorizontalFlip(p=0.5),
                    transforms_v2.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
                ]
            )
            if augment
            else None
        )

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> tuple[Any, int]:
        sample = self.samples[idx]
        image = Image.open(sample.image_path).convert("RGB")
        tensor = to_tensor(image)
        if self._transform is not None:
            tensor = self._transform(tensor)
        band = sample.labels.severity
        if band not in SEVERITY_BANDS:
            raise ValueError(f"sample {sample.sample_id} has no severity label: {band!r}")
        return tensor, SEVERITY_BANDS.index(band)

"""Detection evaluation: mAP@0.5 + per-class AP/PR (torchmetrics), so tail
classes (e.g. Cracked, Corrosion — few boxes) stay visible instead of being
hidden inside one pooled mAP number.

Requires the ``eval`` extra (torchmetrics, pycocotools) on top of ``detection``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import torch
from torchmetrics.detection import MeanAveragePrecision

from insurance_pipeline.ingestion.schema import UnifiedSample

from ..data import DetectionDataset


def evaluate(
    samples: list[UnifiedSample],
    category_to_id: dict[str, int],
    model: Any,
    device: "torch.device",
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    """Run ``model`` over ``samples`` and report mAP + per-class AP/PR.

    ``model`` is any torchvision-style detector already loaded and in eval
    mode; kept as a plain argument (not re-loaded here) so this function is
    testable against an untrained model without a checkpoint on disk.
    """
    id_to_category = {v: k for k, v in category_to_id.items()}
    dataset = DetectionDataset(samples, category_to_id)
    metric = MeanAveragePrecision(iou_thresholds=[iou_threshold], class_metrics=True)

    model.eval()
    with torch.no_grad():
        for idx in range(len(dataset)):
            image, target = dataset[idx]
            output = model([image.to(device)])[0]
            preds = [
                {
                    "boxes": output["boxes"].cpu(),
                    "scores": output["scores"].cpu(),
                    "labels": output["labels"].cpu(),
                }
            ]
            targets = [{"boxes": target["boxes"], "labels": target["labels"]}]
            metric.update(preds, targets)

    result = metric.compute()
    per_class_ap = {}
    if "map_per_class" in result and "classes" in result:
        # torchmetrics returns 0-d scalar tensors (not 1-element 1-d tensors)
        # when exactly one class is present — normalize before zipping.
        classes = torch.atleast_1d(result["classes"]).tolist()
        aps = torch.atleast_1d(result["map_per_class"]).tolist()
        for cls_id, ap in zip(classes, aps):
            per_class_ap[id_to_category.get(int(cls_id), f"cat_{cls_id}")] = ap

    return {
        "iou_threshold": iou_threshold,
        "map": float(result["map"]),
        "map_50": float(result.get("map_50", result["map"])),
        "per_class_ap": per_class_ap,
        "num_samples": len(dataset),
    }


def write_report(report: dict[str, Any], out_path: Path | str) -> None:
    with Path(out_path).open("w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")

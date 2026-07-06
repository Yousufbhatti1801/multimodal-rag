"""Severity evaluation: per-class recall (the named metric in ARCHITECTURE
§4.2) + confusion matrix. Requires the ``detection`` extra (reused for torch).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import torch

from insurance_pipeline.ingestion.schema import UnifiedSample

from ..constants import SEVERITY_BANDS
from ..data import SeverityDataset


def evaluate(samples: list[UnifiedSample], model: Any, device: "torch.device") -> dict[str, Any]:
    """Run ``model`` over ``samples`` and report per-class recall + a confusion
    matrix. ``model`` is a loaded, eval-mode classifier — not re-loaded here,
    so this is testable against an untrained model without a checkpoint."""
    dataset = SeverityDataset(samples, augment=False)
    n = len(SEVERITY_BANDS)
    confusion = [[0] * n for _ in range(n)]

    model.eval()
    with torch.no_grad():
        for idx in range(len(dataset)):
            image, true_label = dataset[idx]
            logits = model(image.unsqueeze(0).to(device))
            pred_label = int(torch.argmax(logits, dim=1)[0])
            confusion[true_label][pred_label] += 1

    per_class_recall = {}
    for i, band in enumerate(SEVERITY_BANDS):
        support = sum(confusion[i])
        per_class_recall[band] = (confusion[i][i] / support) if support else None

    return {
        "bands": list(SEVERITY_BANDS),
        "confusion_matrix": confusion,
        "per_class_recall": per_class_recall,
        "num_samples": len(dataset),
    }


def write_report(report: dict[str, Any], out_path: Path | str) -> None:
    with Path(out_path).open("w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")

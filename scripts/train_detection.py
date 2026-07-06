#!/usr/bin/env python3
"""Fine-tune a COCO-pretrained Faster R-CNN (ResNet-50 FPN v2) on the
``roboflow_coco`` damage-type detections.

Splits by :func:`~insurance_pipeline.claim.data.split_by_provenance` groups
(never by individual sample) so augmented copies of one source photo never
straddle train/eval. Writes ``models/detection-v1/{weights.pt,model_card.json}``.

Usage:
    python scripts/train_detection.py --epochs 5 --eval-fraction 0.15

Requires the ``detection`` and ``eval`` extras:
    pip install -e ".[detection,eval]"
"""
from __future__ import annotations

import argparse
import json
import platform
import random
from datetime import datetime, timezone

import torch
import torchvision
from torch.utils.data import DataLoader
from torchvision.models.detection import (
    FasterRCNN_ResNet50_FPN_V2_Weights,
    fasterrcnn_resnet50_fpn_v2,
)

from insurance_pipeline.claim.config import resolve_models_root
from insurance_pipeline.claim.data import DetectionDataset, build_category_mapping, split_by_provenance
from insurance_pipeline.claim.eval.detection import evaluate, write_report
from insurance_pipeline.ingestion.config import resolve_data_root
from insurance_pipeline.ingestion.constants import TRAIN, VAL
from insurance_pipeline.ingestion.loaders.roboflow import load_roboflow_coco


def _resolve_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def _collate(batch):
    return tuple(zip(*batch))


def _split_train_eval(
    groups: dict[str, list], eval_fraction: float, seed: int
) -> tuple[list, list]:
    """Draw a held-out eval split over provenance groups (the atomic unit),
    within the on-disk ``train`` split only — ``valid``/``test`` stay untouched
    as separate, already-leak-free splits (confirmed zero cross-split overlap
    against the real data, see tests/test_claim_data.py)."""
    keys = sorted(groups)  # deterministic order before shuffling
    rng = random.Random(seed)
    rng.shuffle(keys)
    n_eval = max(1, int(len(keys) * eval_fraction))
    eval_keys, train_keys = keys[:n_eval], keys[n_eval:]
    train_samples = [s for k in train_keys for s in groups[k]]
    eval_samples = [s for k in eval_keys for s in groups[k]]
    return train_samples, eval_samples


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default=None)
    parser.add_argument("--models-root", default=None)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--lr", type=float, default=0.005)
    parser.add_argument("--eval-fraction", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    data_root = resolve_data_root(args.data_root)
    models_root = resolve_models_root(args.models_root)
    out_dir = models_root / "detection-v1"
    out_dir.mkdir(parents=True, exist_ok=True)

    device = _resolve_device()
    print(f"device: {device}")

    all_samples = list(load_roboflow_coco(data_root))
    train_pool = [s for s in all_samples if s.split == TRAIN]
    held_out_val = [s for s in all_samples if s.split == VAL]  # on-disk val, untouched

    groups = split_by_provenance(train_pool)
    train_samples, eval_samples = _split_train_eval(groups, args.eval_fraction, args.seed)
    print(f"train samples: {len(train_samples)}  |  held-out eval samples: {len(eval_samples)}")

    category_to_id = build_category_mapping(all_samples)
    print(f"categories ({len(category_to_id)}): {category_to_id}")

    train_ds = DetectionDataset(train_samples, category_to_id)
    train_loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True, collate_fn=_collate
    )

    num_classes = len(category_to_id) + 1  # + background
    model = fasterrcnn_resnet50_fpn_v2(
        weights=FasterRCNN_ResNet50_FPN_V2_Weights.DEFAULT
    )
    in_features = model.roi_heads.box_predictor.cls_score.in_features
    model.roi_heads.box_predictor = torchvision.models.detection.faster_rcnn.FastRCNNPredictor(
        in_features, num_classes
    )
    model = model.to(device)

    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.SGD(params, lr=args.lr, momentum=0.9, weight_decay=0.0005)

    model.train()
    for epoch in range(args.epochs):
        epoch_loss = 0.0
        for images, targets in train_loader:
            images = [img.to(device) for img in images]
            targets = [{k: v.to(device) for k, v in t.items()} for t in targets]
            loss_dict = model(images, targets)
            loss = sum(loss_dict.values())
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            epoch_loss += loss.detach().item()
        print(f"epoch {epoch + 1}/{args.epochs}  loss={epoch_loss / max(1, len(train_loader)):.4f}")

    torch.save(model.state_dict(), out_dir / "weights.pt")

    print("evaluating on held-out provenance split...")
    held_out_report = evaluate(eval_samples, category_to_id, model, device)
    print("evaluating on on-disk valid split...")
    ondisk_val_report = evaluate(held_out_val, category_to_id, model, device)
    write_report(held_out_report, out_dir / "eval_held_out.json")
    write_report(ondisk_val_report, out_dir / "eval_valid.json")

    model_card = {
        "model": "fasterrcnn_resnet50_fpn_v2",
        "framework": {"torch": torch.__version__, "torchvision": torchvision.__version__},
        "python": platform.python_version(),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "category_names": {v: k for k, v in category_to_id.items()},
        "epochs": args.epochs,
        "seed": args.seed,
        "train_samples": len(train_samples),
        "held_out_eval_samples": len(eval_samples),
        "metrics": {"held_out": held_out_report, "on_disk_valid": ondisk_val_report},
        "notes": "v0 baseline — go-live thresholds are a business/regulatory sign-off "
        "decision (ARCHITECTURE.md §9.1/§9.8), not asserted here.",
    }
    with (out_dir / "model_card.json").open("w") as f:
        json.dump(model_card, f, indent=2)
        f.write("\n")

    print(f"wrote checkpoint + model card to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

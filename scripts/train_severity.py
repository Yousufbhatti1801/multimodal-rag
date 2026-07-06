#!/usr/bin/env python3
"""Fine-tune an ImageNet-pretrained ResNet-50 3-way severity classifier on
``severity_folder`` only — disjoint from the detection label spaces, never
pooled (ARCHITECTURE §4.2). Writes ``models/severity-v1/{weights.pt,model_card.json}``.

Usage:
    python scripts/train_severity.py --epochs 5

Requires the ``detection`` extra (reused for torch/torchvision):
    pip install -e ".[detection]"
"""
from __future__ import annotations

import argparse
import json
import platform
from datetime import datetime, timezone

import torch
import torchvision
from torch.utils.data import DataLoader
from torchvision.models import ResNet50_Weights, resnet50

from insurance_pipeline.claim.config import resolve_models_root
from insurance_pipeline.claim.data import SeverityDataset
from insurance_pipeline.claim.eval.severity import evaluate, write_report
from insurance_pipeline.ingestion.config import resolve_data_root
from insurance_pipeline.ingestion.constants import TRAIN, VAL
from insurance_pipeline.ingestion.loaders.severity import load_severity_folder


def _resolve_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default=None)
    parser.add_argument("--models-root", default=None)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=0.001)
    args = parser.parse_args()

    data_root = resolve_data_root(args.data_root)
    models_root = resolve_models_root(args.models_root)
    out_dir = models_root / "severity-v1"
    out_dir.mkdir(parents=True, exist_ok=True)

    device = _resolve_device()
    print(f"device: {device}")

    all_samples = list(load_severity_folder(data_root))
    train_samples = [s for s in all_samples if s.split == TRAIN]
    val_samples = [s for s in all_samples if s.split == VAL]
    print(f"train: {len(train_samples)}  |  val: {len(val_samples)}")

    train_ds = SeverityDataset(train_samples, augment=True)
    # drop_last: a trailing batch of size 1 crashes BatchNorm in training mode.
    train_loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True, drop_last=len(train_ds) > args.batch_size
    )

    model = resnet50(weights=ResNet50_Weights.DEFAULT)
    model.fc = torch.nn.Linear(model.fc.in_features, 3)  # minor/moderate/severe
    model = model.to(device)

    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    criterion = torch.nn.CrossEntropyLoss()

    model.train()
    for epoch in range(args.epochs):
        epoch_loss = 0.0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            logits = model(images)
            loss = criterion(logits, labels)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            epoch_loss += loss.detach().item()
        print(f"epoch {epoch + 1}/{args.epochs}  loss={epoch_loss / max(1, len(train_loader)):.4f}")

    torch.save(model.state_dict(), out_dir / "weights.pt")

    print("evaluating on validation split...")
    val_report = evaluate(val_samples, model, device)
    write_report(val_report, out_dir / "eval_val.json")

    model_card = {
        "model": "resnet50",
        "framework": {"torch": torch.__version__, "torchvision": torchvision.__version__},
        "python": platform.python_version(),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "bands": ["minor", "moderate", "severe"],
        "epochs": args.epochs,
        "train_samples": len(train_samples),
        "val_samples": len(val_samples),
        "metrics": {"validation": val_report},
        "notes": "v0 baseline — go-live thresholds are a business/regulatory sign-off "
        "decision (ARCHITECTURE.md §9.1/§9.8), not asserted here. Severity band only "
        "— no monetary figure is produced anywhere in this stage.",
    }
    with (out_dir / "model_card.json").open("w") as f:
        json.dump(model_card, f, indent=2)
        f.write("\n")

    print(f"wrote checkpoint + model card to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

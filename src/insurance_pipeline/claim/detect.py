"""Damage-type detection stage: torchvision Faster R-CNN, fine-tuned on
``roboflow_coco`` (ARCHITECTURE §4.1).

Guarded import: this module is only usable with the ``detection`` extra
installed (``pip install -e ".[detection]"``). ``claim/config.py`` only wires
:class:`DetectorStage` into the ``STAGES`` registry when :func:`available`
returns True; without the extra, ``NullDetector`` remains the default so the
walking skeleton keeps running anywhere.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from insurance_pipeline.ingestion.constants import DOMAIN_DAMAGE_TYPE
from insurance_pipeline.ingestion.schema import Detection

from .schema import ClaimPhoto
from .stages import PerImageSignals, StageError

try:
    import torch
    from torchvision.models.detection import fasterrcnn_resnet50_fpn_v2
    from torchvision.transforms.functional import to_tensor

    _TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by CI without the extra
    _TORCH_AVAILABLE = False


def available() -> bool:
    return _TORCH_AVAILABLE


# Model output class index -> damage-type category name (background is index 0).
# Written to model_card.json at training time; loaded here from the checkpoint dir.
def _load_category_names(model_card: dict[str, Any]) -> dict[int, str]:
    return {int(k): v for k, v in model_card["category_names"].items()}


def _resolve_device() -> "torch.device":
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


@dataclass
class DetectorStage:
    """Loads a fine-tuned Faster R-CNN checkpoint and emits ``Detection``s.

    Boxes below ``min_score`` are dropped before they ever reach the
    orchestrator — the policy threshold is enforced here, at the perception
    boundary, not downstream.
    """

    model_dir: Path
    min_score: float = 0.5
    name: str = field(default="detection", init=False)
    _model: Any = field(default=None, init=False, repr=False)
    _device: Any = field(default=None, init=False, repr=False)
    _category_names: dict[int, str] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        if not _TORCH_AVAILABLE:
            raise StageError(
                self.name,
                "torch/torchvision not installed — pip install -e '.[detection]'",
            )
        model_dir = Path(self.model_dir)
        card_path = model_dir / "model_card.json"
        if not card_path.is_file():
            raise StageError(self.name, f"model card not found: {card_path}")
        with card_path.open() as f:
            card = json.load(f)
        self._category_names = _load_category_names(card)

        num_classes = len(self._category_names) + 1  # + background
        model = fasterrcnn_resnet50_fpn_v2(weights=None, num_classes=num_classes)
        checkpoint_path = model_dir / "weights.pt"
        state = torch.load(checkpoint_path, map_location="cpu")
        model.load_state_dict(state)
        model.eval()

        self._device = _resolve_device()
        self._model = model.to(self._device)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        path = Path(photo.image_path)
        if not path.is_file():
            raise StageError(self.name, f"photo not found: {path}")

        from PIL import Image  # Pillow: already a `detection`-extra transitive dep

        try:
            image = Image.open(path).convert("RGB")
        except Exception as exc:  # pragma: no cover - corrupt/unreadable file
            raise StageError(self.name, f"unreadable image: {exc}") from exc

        tensor = to_tensor(image).to(self._device)
        with torch.no_grad():
            output = self._model([tensor])[0]

        detections = []
        for box, label, score in zip(
            output["boxes"].tolist(), output["labels"].tolist(), output["scores"].tolist()
        ):
            if score < self.min_score:
                continue
            x0, y0, x1, y1 = box
            category = self._category_names.get(label, f"cat_{label}")
            w, h = x1 - x0, y1 - y0
            detections.append(
                Detection(
                    bbox_xywh=[x0, y0, w, h],
                    category=category,
                    category_domain=DOMAIN_DAMAGE_TYPE,
                    area=w * h,
                )
            )
        return PerImageSignals(detections=detections)

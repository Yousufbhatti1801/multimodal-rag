"""Severity classification stage: torchvision ResNet-50, fine-tuned on
``severity_folder`` only (ARCHITECTURE §4.2). Disjoint from detection —
never pooled with the roboflow/vehide label spaces.

Guarded import, mirrors :mod:`detect`: only usable with the ``detection``
extra installed. ``claim/config.py`` wires :class:`SeverityStage` into the
``STAGES`` registry only when :func:`available` returns True.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .constants import SEVERITY_BANDS
from .schema import ClaimPhoto
from .stages import PerImageSignals, StageError

try:
    import torch
    from torchvision.models import resnet50
    from torchvision.transforms.functional import to_tensor

    _TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by CI without the extra
    _TORCH_AVAILABLE = False


def available() -> bool:
    return _TORCH_AVAILABLE


def _resolve_device() -> "torch.device":
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


@dataclass
class SeverityStage:
    """Loads a fine-tuned ResNet-50 checkpoint and emits a severity band.

    Below ``min_confidence`` the stage returns ``None`` — an unconfident guess
    is review pressure, not a value (fail-safe, ARCHITECTURE §3).
    """

    model_dir: Path
    min_confidence: float = 0.5
    name: str = field(default="severity", init=False)
    _model: Any = field(default=None, init=False, repr=False)
    _device: Any = field(default=None, init=False, repr=False)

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

        model = resnet50(weights=None)
        model.fc = torch.nn.Linear(model.fc.in_features, len(SEVERITY_BANDS))
        state = torch.load(model_dir / "weights.pt", map_location="cpu")
        model.load_state_dict(state)
        model.eval()

        self._device = _resolve_device()
        self._model = model.to(self._device)

    def run(self, photo: ClaimPhoto) -> PerImageSignals:
        path = Path(photo.image_path)
        if not path.is_file():
            raise StageError(self.name, f"photo not found: {path}")

        from PIL import Image

        try:
            image = Image.open(path).convert("RGB")
        except Exception as exc:  # pragma: no cover - corrupt/unreadable file
            raise StageError(self.name, f"unreadable image: {exc}") from exc

        tensor = to_tensor(image).unsqueeze(0).to(self._device)
        with torch.no_grad():
            logits = self._model(tensor)
            probs = torch.softmax(logits, dim=1)[0]
            confidence, idx = torch.max(probs, dim=0)

        band = SEVERITY_BANDS[int(idx)] if float(confidence) >= self.min_confidence else None
        return PerImageSignals(severity_band=band)

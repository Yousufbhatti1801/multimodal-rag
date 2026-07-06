from __future__ import annotations

import json
from pathlib import Path

import pytest

from insurance_pipeline.ingestion import load_severity_folder

torch = pytest.importorskip("torch")
torchvision = pytest.importorskip("torchvision")

from insurance_pipeline.claim.data import SeverityDataset  # noqa: E402
from insurance_pipeline.claim.schema import ClaimPhoto  # noqa: E402
from insurance_pipeline.claim.severity import SeverityStage  # noqa: E402

pytestmark = pytest.mark.needs_torch


@pytest.fixture
def severity_samples(mini_data):
    return list(load_severity_folder(mini_data))


def test_severity_dataset_item_shapes(severity_samples):
    ds = SeverityDataset(severity_samples, augment=False)
    assert len(ds) == 6

    tensor, label = ds[0]
    assert tensor.shape[0] == 3  # CHW
    assert label in (0, 1, 2)


def test_severity_dataset_augmented_still_valid_shape(severity_samples):
    ds = SeverityDataset(severity_samples, augment=True)
    tensor, label = ds[0]
    assert tensor.shape[0] == 3
    assert label in (0, 1, 2)


def _write_fake_checkpoint(tmp_path: Path) -> Path:
    from torchvision.models import resnet50

    model_dir = tmp_path / "severity-v1"
    model_dir.mkdir()
    model = resnet50(weights=None)
    model.fc = torch.nn.Linear(model.fc.in_features, 3)
    torch.save(model.state_dict(), model_dir / "weights.pt")
    with (model_dir / "model_card.json").open("w") as f:
        json.dump({"bands": ["minor", "moderate", "severe"]}, f)
    return model_dir


def test_severity_stage_untrained_forward_pass(tmp_path, mini_data):
    model_dir = _write_fake_checkpoint(tmp_path)
    stage = SeverityStage(model_dir=model_dir, min_confidence=0.0)

    image_path = mini_data / "data3a" / "training" / "01-minor" / "m1.jpg"
    signals = stage.run(ClaimPhoto(image_path=str(image_path)))

    assert signals.severity_band in ("minor", "moderate", "severe")


def test_severity_stage_low_confidence_returns_none(tmp_path, mini_data):
    model_dir = _write_fake_checkpoint(tmp_path)
    stage = SeverityStage(model_dir=model_dir, min_confidence=1.1)  # unreachable

    image_path = mini_data / "data3a" / "training" / "01-minor" / "m1.jpg"
    signals = stage.run(ClaimPhoto(image_path=str(image_path)))

    assert signals.severity_band is None


def test_severity_stage_missing_photo_raises(tmp_path):
    from insurance_pipeline.claim.stages import StageError

    model_dir = _write_fake_checkpoint(tmp_path)
    stage = SeverityStage(model_dir=model_dir)
    with pytest.raises(StageError):
        stage.run(ClaimPhoto(image_path="/nonexistent/x.jpg"))

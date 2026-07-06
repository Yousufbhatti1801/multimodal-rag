from __future__ import annotations

import json
from pathlib import Path

import pytest

from insurance_pipeline.claim.data import build_category_mapping
from insurance_pipeline.ingestion import load_roboflow_coco

torch = pytest.importorskip("torch")
torchvision = pytest.importorskip("torchvision")

from insurance_pipeline.claim.data import DetectionDataset  # noqa: E402
from insurance_pipeline.claim.detect import DetectorStage  # noqa: E402
from insurance_pipeline.claim.schema import ClaimPhoto  # noqa: E402

PROVENANCE_DATA = Path(__file__).parent / "fixtures" / "provenance_data"

pytestmark = pytest.mark.needs_torch


@pytest.fixture
def roboflow_samples():
    return list(load_roboflow_coco(PROVENANCE_DATA))


def test_category_mapping_is_stable_and_1_indexed(roboflow_samples):
    mapping = build_category_mapping(roboflow_samples)
    assert mapping == {"Dent": 1, "Scratch": 2}


def test_detection_dataset_item_shapes(roboflow_samples):
    mapping = build_category_mapping(roboflow_samples)
    ds = DetectionDataset(roboflow_samples, mapping)
    assert len(ds) == 5

    tensor, target = ds[0]
    assert tensor.shape[0] == 3  # CHW
    assert target["boxes"].shape[1] == 4
    assert target["boxes"].shape[0] == target["labels"].shape[0]
    assert target["labels"].dtype == torch.int64


def _write_fake_checkpoint(tmp_path: Path, category_names: dict[int, str]) -> Path:
    from torchvision.models.detection import fasterrcnn_resnet50_fpn_v2

    model_dir = tmp_path / "detection-v1"
    model_dir.mkdir()
    num_classes = len(category_names) + 1
    model = fasterrcnn_resnet50_fpn_v2(weights=None, num_classes=num_classes)
    torch.save(model.state_dict(), model_dir / "weights.pt")
    with (model_dir / "model_card.json").open("w") as f:
        json.dump({"category_names": {str(k): v for k, v in category_names.items()}}, f)
    return model_dir


def test_detector_stage_untrained_forward_pass(tmp_path):
    category_names = {1: "Dent", 2: "Scratch"}
    model_dir = _write_fake_checkpoint(tmp_path, category_names)
    stage = DetectorStage(model_dir=model_dir, min_score=0.0)

    image_path = PROVENANCE_DATA / "Car Damages Kaggle.v1i.coco" / "train" / "p1.jpg"
    signals = stage.run(ClaimPhoto(image_path=str(image_path)))

    assert signals.detections is not None
    for det in signals.detections:
        assert det.category in category_names.values()
        assert det.category_domain == "damage_type"
        assert len(det.bbox_xywh) == 4


def test_detector_stage_missing_photo_raises(tmp_path):
    from insurance_pipeline.claim.stages import StageError

    model_dir = _write_fake_checkpoint(tmp_path, {1: "Dent"})
    stage = DetectorStage(model_dir=model_dir)
    with pytest.raises(StageError):
        stage.run(ClaimPhoto(image_path="/nonexistent/x.jpg"))

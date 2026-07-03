from dataclasses import asdict

from insurance_pipeline.ingestion import Detection, TaskLabels, UnifiedSample


def test_detection_roundtrip():
    d = Detection(
        bbox_xywh=[1.0, 2.0, 3.0, 4.0],
        category="Dent",
        category_domain="damage_type",
        area=12.0,
        iscrowd=0,
        has_segmentation=True,
    )
    assert Detection.from_dict(asdict(d)) == d


def test_unified_sample_roundtrip():
    s = UnifiedSample(
        sample_id="roboflow_coco/train/x.jpg",
        source="roboflow_coco",
        split="train",
        image_path="/abs/x.jpg",
        width=640,
        height=640,
        labels=TaskLabels(has_damage=True, severity=None, damage_types=["Dent"], parts=[]),
        detections=[
            Detection([1, 2, 3, 4], "Dent", "damage_type", area=12.0, has_segmentation=True)
        ],
        provenance={"coco_image_id": 0, "annotation_file": "_annotations.coco.json"},
    )
    restored = UnifiedSample.from_dict(s.to_dict())
    assert restored == s


def test_from_dict_tolerates_missing_optionals():
    s = UnifiedSample.from_dict(
        {
            "sample_id": "vehide_archive/test/u.jpg",
            "source": "vehide_archive",
            "split": "test",
            "image_path": "/abs/u.jpg",
            "width": None,
            "height": None,
            "labels": {"has_damage": None},
        }
    )
    assert s.labels.has_damage is None
    assert s.detections == []
    assert s.labels.damage_types == []

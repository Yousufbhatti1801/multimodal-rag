from pathlib import Path

from insurance_pipeline.ingestion import load_all


def test_all_image_paths_exist(mini_data):
    for s in load_all(mini_data):
        assert Path(s.image_path).exists(), f"missing: {s.image_path}"


def test_sample_ids_unique(mini_data):
    ids = [s.sample_id for s in load_all(mini_data)]
    assert len(ids) == len(set(ids))


def test_bbox_shape(mini_data):
    for s in load_all(mini_data):
        for d in s.detections:
            assert len(d.bbox_xywh) == 4
            assert all(isinstance(x, float) for x in d.bbox_xywh)

from insurance_pipeline.ingestion.coco import (
    category_map,
    index_annotations,
    seg_present,
)


def test_category_map_skips_placeholder_supercategory():
    coco = {
        "categories": [
            {"id": 0, "name": "car-damages", "supercategory": "none"},
            {"id": 4, "name": "Dent", "supercategory": "car-damages"},
        ]
    }
    m = category_map(coco)
    assert m == {4: "Dent"}
    assert 0 not in m


def test_index_annotations_groups_by_image():
    coco = {
        "annotations": [
            {"id": 0, "image_id": 1, "category_id": 4, "bbox": []},
            {"id": 1, "image_id": 1, "category_id": 8, "bbox": []},
            {"id": 2, "image_id": 2, "category_id": 4, "bbox": []},
        ]
    }
    by_img = index_annotations(coco)
    assert len(by_img[1]) == 2
    assert len(by_img[2]) == 1
    assert 3 not in by_img


def test_seg_present_edge_cases():
    assert seg_present({"segmentation": [[1, 2, 3, 4, 5, 6]]}) is True
    assert seg_present({"segmentation": []}) is False
    assert seg_present({"segmentation": [[]]}) is False
    assert seg_present({}) is False

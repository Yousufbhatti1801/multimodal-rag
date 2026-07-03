"""Exact counts on the mini fixtures — the regression guard that the packaged
loaders preserve the prototype's logic. If a refactor changes any number here,
it changed behavior."""
from __future__ import annotations

from insurance_pipeline.ingestion import (
    collect_stats,
    load_all,
    load_roboflow_coco,
    load_severity_folder,
    load_vehide_archive,
)


def test_total_counts(mini_data):
    st = collect_stats(mini_data)
    assert st.total_samples == 14
    assert st.total_detections == 8
    assert st.missing_files == 0
    assert dict(st.per_source) == {
        "roboflow_coco": 4,
        "vehide_archive": 4,
        "severity_folder": 6,
    }


def test_per_split(mini_data):
    st = collect_stats(mini_data)
    per = {f"{s}/{sp}": v for (s, sp), v in st.per_source_split.items()}
    assert per == {
        "roboflow_coco/train": 2,
        "roboflow_coco/val": 1,
        "roboflow_coco/test": 1,
        "vehide_archive/train": 2,
        "vehide_archive/val": 1,
        "vehide_archive/test": 1,
        "severity_folder/train": 3,
        "severity_folder/val": 3,
    }


def test_severity_and_boxes(mini_data):
    st = collect_stats(mini_data)
    assert dict(st.severities) == {"minor": 2, "moderate": 2, "severe": 2}
    assert dict(st.damage_types) == {"Dent": 2, "Scratch": 2}
    assert dict(st.parts) == {"door": 1, "hood": 1}


def test_roboflow_split_normalization_and_labels(mini_data):
    by_id = {s.sample_id: s for s in load_roboflow_coco(mini_data)}
    # on-disk "valid" -> canonical "val"
    assert "roboflow_coco/val/rf_v.jpg" in by_id
    # empty-annotation image is has_damage=False, not None
    assert by_id["roboflow_coco/test/rf_t.jpg"].labels.has_damage is False
    rf_a = by_id["roboflow_coco/train/rf_a.jpg"]
    assert rf_a.labels.has_damage is True
    assert rf_a.labels.damage_types == ["Dent", "Scratch"]
    # one box has a real polygon, one is empty
    seg_flags = sorted(d.has_segmentation for d in rf_a.detections)
    assert seg_flags == [False, True]
    assert all(d.category_domain == "damage_type" for d in rf_a.detections)


def test_vehide_merge_by_filename(mini_data):
    by_id = {s.sample_id: s for s in load_vehide_archive(mini_data)}
    shared = by_id["vehide_archive/train/shared.jpg"]
    # both a damage box and a part box merged onto one record
    domains = sorted({d.category_domain for d in shared.detections})
    assert domains == ["damage", "part"]
    assert shared.labels.has_damage is True
    assert shared.labels.parts == ["door"]
    # provenance records both contributing files
    assert len(shared.provenance["annotation_files"]) == 2

    # parts-only image: has a part but no damage box -> has_damage False
    parts_only = by_id["vehide_archive/train/parts_only.jpg"]
    assert parts_only.labels.has_damage is False
    assert parts_only.labels.parts == ["hood"]


def test_vehide_unlabeled_test_is_none(mini_data):
    by_id = {s.sample_id: s for s in load_vehide_archive(mini_data)}
    unlabeled = by_id["vehide_archive/test/unlabeled.jpg"]
    assert unlabeled.labels.has_damage is None
    assert unlabeled.detections == []


def test_severity_labels_and_split_normalization(mini_data):
    samples = list(load_severity_folder(mini_data))
    # on-disk "training"/"validation" -> "train"/"val"
    assert {s.split for s in samples} == {"train", "val"}
    assert all(s.labels.has_damage is True for s in samples)
    assert all(s.detections == [] for s in samples)
    assert {s.labels.severity for s in samples} == {"minor", "moderate", "severe"}


def test_sources_filter(mini_data):
    only_sev = list(load_all(mini_data, sources=["severity_folder"]))
    assert len(only_sev) == 6
    assert all(s.source == "severity_folder" for s in only_sev)

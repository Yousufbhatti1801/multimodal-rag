from __future__ import annotations

from pathlib import Path

import pytest

from insurance_pipeline.claim.data import provenance_key, split_by_provenance
from insurance_pipeline.ingestion import load_roboflow_coco

PROVENANCE_DATA = Path(__file__).parent / "fixtures" / "provenance_data"
REAL_DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def roboflow_samples():
    return list(load_roboflow_coco(PROVENANCE_DATA))


def test_split_by_provenance_groups_augmented_copies(roboflow_samples):
    groups = split_by_provenance(roboflow_samples)

    assert len(roboflow_samples) == 5
    assert len(groups) == 3  # 3 unique source photos

    by_file = {Path(s.image_path).name: s for s in roboflow_samples}
    photo1_group = provenance_key(by_file["p1.jpg"])
    assert photo1_group == provenance_key(by_file["p1_aug1.jpg"])
    assert photo1_group == provenance_key(by_file["p1_aug2.jpg"])
    assert len(groups[photo1_group]) == 3

    assert provenance_key(by_file["p2.jpg"]) != photo1_group
    assert provenance_key(by_file["p3_aug1.jpg"]) != photo1_group


def test_split_by_provenance_no_group_spans_naive_boundary(roboflow_samples):
    """The atomic unit for any further split must be the whole group."""
    groups = split_by_provenance(roboflow_samples)
    seen_files = set()
    for members in groups.values():
        for s in members:
            seen_files.add(Path(s.image_path).name)
    assert len(seen_files) == 5


def test_non_roboflow_samples_are_their_own_group(mini_data):
    from insurance_pipeline.ingestion import load_severity_folder

    samples = list(load_severity_folder(mini_data))
    groups = split_by_provenance(samples)
    assert len(groups) == len(samples)


@pytest.mark.real_data
@pytest.mark.skipif(not REAL_DATA.is_dir(), reason="real data/ tree not present")
def test_real_roboflow_provenance_split_has_no_leakage():
    samples = list(load_roboflow_coco(REAL_DATA))
    groups = split_by_provenance(samples)

    # Zero cross-split leakage: no source-photo group spans more than one split.
    for members in groups.values():
        assert len({s.split for s in members}) == 1

    assert len(groups) == 814  # unique source photos across all splits (train 651 / val 122 / test 41)

"""Full-fidelity checks against the real data/ tree.

Skipped automatically when data/ is absent (e.g. CI without the datasets), so the
default fast suite never needs the ~3,800 images. Counts are locked to the values
documented in .claude/skills/data_ingestion/references/datasets.md.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from insurance_pipeline.ingestion import collect_stats

REAL_DATA = Path(__file__).resolve().parents[1] / "data"

pytestmark = [
    pytest.mark.real_data,
    pytest.mark.skipif(not REAL_DATA.is_dir(), reason="real data/ tree not present"),
]


def test_documented_totals():
    st = collect_stats(REAL_DATA)
    assert st.total_samples == 3825
    assert st.total_detections == 24161
    assert st.missing_files == 0


def test_documented_per_source():
    st = collect_stats(REAL_DATA)
    assert dict(st.per_source) == {
        "roboflow_coco": 2116,
        "vehide_archive": 78,
        "severity_folder": 1631,
    }


def test_documented_severity_balance():
    st = collect_stats(REAL_DATA)
    assert dict(st.severities) == {"minor": 534, "moderate": 538, "severe": 559}


def test_documented_damage_type_boxes():
    st = collect_stats(REAL_DATA)
    assert dict(st.damage_types) == {
        "Broken part": 1730,
        "Dent": 1641,
        "Scratch": 1355,
        "Missing part": 1131,
        "Paint chip": 717,
        "Flaking": 280,
        "Corrosion": 263,
        "Cracked": 183,
    }


def test_documented_part_boxes():
    st = collect_stats(REAL_DATA)
    assert dict(st.parts) == {
        "headlamp": 57,
        "door": 41,
        "front_bumper": 37,
        "hood": 31,
        "rear_bumper": 27,
    }

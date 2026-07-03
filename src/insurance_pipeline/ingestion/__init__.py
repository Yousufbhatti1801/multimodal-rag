"""Unified data ingestion for the Multimodal Insurance Claim Verification project.

Normalizes three heterogeneous on-disk car-damage datasets into a single record
schema (:class:`UnifiedSample`) so downstream code never touches the raw layouts:

  1. roboflow_coco   -> "Car Damages Kaggle.v1i.coco"  (COCO detection, 8 damage types)
  2. vehide_archive  -> "archive (1)"                   (COCO detection, damage + 5 parts)
  3. severity_folder -> "data3a"                        (ImageFolder, minor/moderate/severe)

Typical use::

    from insurance_pipeline.ingestion import load_all, UnifiedSample

    for s in load_all():                 # streams across all sources
        if s.labels.severity == "severe":
            ...  # s.image_path, s.detections, s.labels
"""
from __future__ import annotations

from .config import LOADERS, SOURCES, load_all, resolve_data_root
from .loaders import (
    load_roboflow_coco,
    load_severity_folder,
    load_vehide_archive,
)
from .manifest import read_manifest, write_manifest, write_manifest_from
from .schema import Detection, TaskLabels, UnifiedSample
from .stats import Stats, collect_stats

__all__ = [
    # schema
    "UnifiedSample",
    "Detection",
    "TaskLabels",
    # loaders
    "load_all",
    "load_roboflow_coco",
    "load_vehide_archive",
    "load_severity_folder",
    "LOADERS",
    "SOURCES",
    "resolve_data_root",
    # manifest
    "write_manifest",
    "write_manifest_from",
    "read_manifest",
    # stats
    "collect_stats",
    "Stats",
]

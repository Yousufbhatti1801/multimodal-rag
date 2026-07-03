"""Per-source loaders.

The three source loaders live here. The ``SOURCES`` registry, ``LOADERS`` map, and
the top-level ``load_all`` generator live in :mod:`..config` (which imports these
modules), and are exposed from the package root ``insurance_pipeline.ingestion``.
"""
from __future__ import annotations

from .roboflow import load_roboflow_coco
from .severity import load_severity_folder
from .vehide import load_vehide_archive

__all__ = [
    "load_roboflow_coco",
    "load_vehide_archive",
    "load_severity_folder",
]

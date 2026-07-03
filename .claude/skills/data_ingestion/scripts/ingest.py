#!/usr/bin/env python3
"""DEPRECATED shim — ingestion now lives in the ``insurance_pipeline.ingestion`` package.

This module is kept only so the previously-documented commands keep working during
migration:

    python3 ingest.py stats
    from ingest import load_all

Prefer the package instead:

    pip install -e ".[images]"      # from the repo root
    insurance-ingest stats
    from insurance_pipeline.ingestion import load_all, UnifiedSample

The shim will be removed in a later cleanup.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

warnings.warn(
    "ingest.py is deprecated; use `insurance-ingest` / "
    "`from insurance_pipeline.ingestion import ...` instead.",
    DeprecationWarning,
    stacklevel=2,
)

# Make the package importable when running from a source checkout without an install.
_REPO_ROOT = Path(__file__).resolve().parents[4]
_SRC = _REPO_ROOT / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

# Re-export the public API so `from ingest import <name>` keeps working.
from insurance_pipeline.ingestion import (  # noqa: E402,F401
    LOADERS,
    Detection,
    TaskLabels,
    UnifiedSample,
    collect_stats,
    load_all,
    load_roboflow_coco,
    load_severity_folder,
    load_vehide_archive,
    read_manifest,
    resolve_data_root,
    write_manifest,
)
from insurance_pipeline.ingestion.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())

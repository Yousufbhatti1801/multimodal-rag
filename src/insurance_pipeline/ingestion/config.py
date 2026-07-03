"""Data-root resolution and the source registry.

The ``SOURCES`` registry is the single place that knows which loaders exist, which
folder each reads, and whether it accepts ``read_sizes``. Both the top-level
``load_all`` and the CLI's source validation are driven from it, so adding a fourth
dataset later is one registry entry.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Optional

from .constants import SOURCE_ROBOFLOW, SOURCE_SEVERITY, SOURCE_VEHIDE
from .loaders.roboflow import FOLDER as ROBOFLOW_FOLDER, load_roboflow_coco
from .loaders.severity import FOLDER as SEVERITY_FOLDER, load_severity_folder
from .loaders.vehide import FOLDER as VEHIDE_FOLDER, load_vehide_archive
from .schema import UnifiedSample

# Environment variable that overrides data-root discovery.
DATA_ROOT_ENV = "INSURANCE_DATA_ROOT"


def resolve_data_root(explicit: Optional[Path | str] = None) -> Path:
    """Resolve the ``data/`` directory.

    Precedence: explicit arg > ``$INSURANCE_DATA_ROOT`` > ``<cwd>/data`` >
    a project-relative fallback (repo root inferred from this file's location, which
    holds while running from a source checkout).
    """
    if explicit is not None:
        return Path(explicit)

    env = os.environ.get(DATA_ROOT_ENV)
    if env:
        return Path(env)

    cwd_data = Path.cwd() / "data"
    if cwd_data.is_dir():
        return cwd_data

    # Fallback for source checkouts: src/insurance_pipeline/ingestion/config.py
    #   parents[3] == repo root.
    return Path(__file__).resolve().parents[3] / "data"


@dataclass(frozen=True)
class SourceSpec:
    """Describes one raw dataset and how to load it."""

    key: str
    folder: str
    loader: Callable[..., Iterator[UnifiedSample]]
    supports_read_sizes: bool = False

    def load(self, data_root: Path, read_sizes: bool = False) -> Iterator[UnifiedSample]:
        if self.supports_read_sizes:
            return self.loader(data_root, read_sizes=read_sizes)
        return self.loader(data_root)


SOURCES: dict[str, SourceSpec] = {
    SOURCE_ROBOFLOW: SourceSpec(SOURCE_ROBOFLOW, ROBOFLOW_FOLDER, load_roboflow_coco),
    SOURCE_VEHIDE: SourceSpec(SOURCE_VEHIDE, VEHIDE_FOLDER, load_vehide_archive),
    SOURCE_SEVERITY: SourceSpec(
        SOURCE_SEVERITY, SEVERITY_FOLDER, load_severity_folder, supports_read_sizes=True
    ),
}

# Backwards-compatible name: maps source key -> the plain loader callable.
LOADERS = {key: spec.loader for key, spec in SOURCES.items()}


def load_all(
    data_root: Optional[Path | str] = None,
    sources: Optional[list[str]] = None,
    read_sizes: bool = False,
) -> Iterator[UnifiedSample]:
    """Yield :class:`UnifiedSample` records across the requested sources.

    Streams (generator), so it is safe on the full dataset. ``data_root=None``
    resolves via :func:`resolve_data_root`. ``sources=None`` means all sources.
    """
    root = resolve_data_root(data_root)
    keys = sources or list(SOURCES)
    for key in keys:
        yield from SOURCES[key].load(root, read_sizes=read_sizes)

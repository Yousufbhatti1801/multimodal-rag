"""Dataset statistics as data (no printing — the CLI handles presentation)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .config import load_all


@dataclass
class Stats:
    total_samples: int = 0
    total_detections: int = 0
    missing_files: int = 0
    per_source: Counter = field(default_factory=Counter)
    per_source_split: Counter = field(default_factory=Counter)   # keyed by (source, split)
    severities: Counter = field(default_factory=Counter)
    damage_types: Counter = field(default_factory=Counter)       # box counts
    parts: Counter = field(default_factory=Counter)              # box counts


def collect_stats(
    data_root: Optional[Path | str] = None,
    sources: Optional[list[str]] = None,
) -> Stats:
    """Stream all samples once and aggregate counts."""
    st = Stats()
    for s in load_all(data_root, sources):
        st.total_samples += 1
        st.per_source[s.source] += 1
        st.per_source_split[(s.source, s.split)] += 1
        if s.labels.severity:
            st.severities[s.labels.severity] += 1
        for t in s.labels.damage_types:
            st.damage_types[t] += 1
        for p in s.labels.parts:
            st.parts[p] += 1
        st.total_detections += len(s.detections)
        if not Path(s.image_path).exists():
            st.missing_files += 1
    return st

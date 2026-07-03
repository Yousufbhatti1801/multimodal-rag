"""Read/write a JSONL manifest — one :class:`UnifiedSample` per line.

A materialized manifest is easy to load into pandas, a torch ``Dataset``, or to
diff/version for reproducible training.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Iterator, Optional

from .config import load_all
from .schema import UnifiedSample


def write_manifest(
    out: Path | str,
    data_root: Optional[Path | str] = None,
    sources: Optional[list[str]] = None,
    read_sizes: bool = False,
) -> int:
    """Write every unified sample as one JSON object per line. Returns the count."""
    out_path = Path(out)
    n = 0
    with out_path.open("w") as f:
        for s in load_all(data_root, sources, read_sizes=read_sizes):
            f.write(json.dumps(s.to_dict()) + "\n")
            n += 1
    return n


def write_manifest_from(samples: Iterable[UnifiedSample], out: Path | str) -> int:
    """Write an explicit iterable of samples to a JSONL manifest. Returns the count."""
    out_path = Path(out)
    n = 0
    with out_path.open("w") as f:
        for s in samples:
            f.write(json.dumps(s.to_dict()) + "\n")
            n += 1
    return n


def read_manifest(path: Path | str) -> Iterator[UnifiedSample]:
    """Stream :class:`UnifiedSample` records back from a JSONL manifest."""
    with Path(path).open() as f:
        for line in f:
            line = line.strip()
            if line:
                yield UnifiedSample.from_dict(json.loads(line))

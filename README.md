# Multimodal Insurance Claim Verification

Foundation for a system that helps a claims team verify **exterior-damage** insurance
claims by analyzing photos, structured claim data, and supporting documents together,
producing an explainable recommendation for a human adjuster (see [`SCOPE.md`](SCOPE.md)).

## Installation

```bash
pip install -e ".[dev,images]"
```

Core ingestion is stdlib-only. The `images` extra (Pillow) is needed only to read image
dimensions for the severity dataset (`--read-sizes`); `dev` adds pytest/mypy/ruff.

## Data ingestion

Three heterogeneous car-damage datasets under `data/` are normalized into one
`UnifiedSample` record schema so downstream code never touches the raw layouts.

```python
from insurance_pipeline.ingestion import load_all, UnifiedSample

for s in load_all():                     # streams across all sources
    if s.labels.severity == "severe":
        ...  # s.image_path, s.detections, s.labels
```

CLI:

```bash
insurance-ingest stats                                   # counts per source/split/label
insurance-ingest peek --n 2                              # sample records as JSON
insurance-ingest manifest --out data/unified_manifest.jsonl --read-sizes
```

See [`.claude/skills/data_ingestion/SKILL.md`](.claude/skills/data_ingestion/SKILL.md)
for the full schema, task boundaries, and dataset reference.

## Tests

```bash
pytest -m "not real_data"    # fast, uses tiny committed fixtures (no dataset needed)
pytest                       # full suite, incl. checks against the real data/ tree
```

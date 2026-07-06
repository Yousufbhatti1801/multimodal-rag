# Multimodal Insurance Claim Verification

A system that helps a claims team verify **exterior-damage** insurance claims by
analyzing photos, structured claim data, and supporting documents together, producing
an explainable `approve`/`review`/`reject` recommendation for a human adjuster — the
human always owns the final decision (see [`SCOPE.md`](SCOPE.md) and
[`ARCHITECTURE.md`](ARCHITECTURE.md)).

## Installation

```bash
pip install -e ".[dev,images]"                          # ingestion only
pip install -e ".[dev,detection,eval,consistency,duplicate]"   # full claim pipeline
```

Core is stdlib-only. Each capability is an optional extra: `detection` (torch/
torchvision — damage detection + severity models), `eval` (torchmetrics/pycocotools —
detection eval), `consistency` (openai/python-dotenv/pydantic — the VLM consistency
check; needs `OPENAI_API_KEY` in a local `.env`, never committed), `duplicate`
(imagehash/open-clip-torch — duplicate detection + precedent retrieval, both reuse the
same CLIP embedding infra). `dev` adds pytest/mypy/ruff.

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

## Claim verification

Built on top of ingestion: a `Claim` bundle (photos + form + documents) flows through
per-image perception (damage detection, severity, tamper, duplicate), a per-claim
consistency check (VLM), precedent retrieval (multimodal RAG over adjudicated history),
and a transparent `RoutingPolicy` scoring layer, producing a `ClaimAssessment` plus an
append-only audit record. See `ARCHITECTURE.md` for the full design and `CLAUDE.md` for
the command reference.

```bash
insurance-claim demo --image path/to/photo.jpg          # synthetic claim, all available stages
insurance-claim assess --claim claim.json --stages detection,severity,consistency,tamper
insurance-claim policy show --policy policies/v0-placeholder.json
insurance-claim audit tail -n 5
insurance-claim eval end-to-end --limit 50               # precision/recall + triage rate + precedent ablation
```

Training/seeding scripts (`scripts/train_detection.py`, `scripts/train_severity.py`,
`scripts/seed_duplicate_index.py`, `scripts/seed_precedent_store.py`) write model
artifacts to `models/` and runtime stores to `stores/` (both gitignored, reproduced
locally). Without a trained checkpoint, `detection`/`severity` fall back to a
dependency-free null stage rather than erroring — the pipeline runs anywhere.

## Tests

```bash
pytest -m "not real_data and not needs_torch"   # fast, tiny fixtures, no dataset/heavy deps
pytest -m needs_torch                            # detection/severity/embedding model tests (slow)
pytest                                           # full suite, incl. checks against real data/
```

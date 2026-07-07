# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

Multimodal Insurance Claim Verification — a system that helps a claims team verify
**exterior vehicle-damage** insurance claims by analyzing photos, structured claim data, and
supporting documents together, producing an explainable `approve` / `review` / `reject`
recommendation for a human adjuster, who owns every final decision. See `SCOPE.md` for the full
product scope (what's in/out for v1) and `ARCHITECTURE.md` for the end-to-end pipeline design
(including a §10 errata note on the OpenAI-vs-Claude VLM provider).

Both layers are implemented: data ingestion (`src/insurance_pipeline/ingestion/`) and the claim
pipeline built on top of it (`src/insurance_pipeline/claim/`).

## Commands

```bash
# Install (core is stdlib-only; extras add optional capability)
pip install -e ".[dev,images]"                                   # ingestion only
pip install -e ".[dev,detection,eval,consistency,duplicate]"     # full claim pipeline
pip install -e ".[dev,api]"                                      # HTTP API (FastAPI)

# Tests
pytest -m "not real_data and not needs_torch"   # fast suite, tiny fixtures, no dataset/heavy deps needed
pytest -m needs_torch            # detection/severity/embedding model tests (slow — real forward passes)
pytest                          # full suite, includes exact-count checks against real data/
pytest tests/test_coco.py       # single file
pytest tests/test_coco.py::test_name   # single test

# Lint / type-check
ruff check .
mypy

# Ingestion CLI (installed as `insurance-ingest`, or `python -m insurance_pipeline.ingestion`)
insurance-ingest stats                                   # counts per source/split/label
insurance-ingest peek --n 2                              # sample records as JSON
insurance-ingest manifest --out data/unified_manifest.jsonl --read-sizes
insurance-ingest --sources roboflow_coco,severity_folder stats   # subset of sources

# Claim CLI (installed as `insurance-claim`, or `python -m insurance_pipeline.claim`)
insurance-claim assess --claim claim.json --stages detection,severity,consistency,tamper
insurance-claim demo --image path/to/photo.jpg           # synthetic claim, all available stages
insurance-claim index {add,stats,seed}                   # duplicate-detection sqlite store
insurance-claim precedent {record,search,stats,seed}     # precedent-retrieval sqlite store
insurance-claim policy {show,validate} --policy policies/v0-placeholder.json
insurance-claim audit {tail,show}                        # append-only audit log
insurance-claim eval end-to-end --limit 50               # precision/recall + triage rate + precedent ablation

# HTTP API (installed with the `api` extra)
uvicorn insurance_pipeline.claim.api:app --reload         # interactive docs at /docs

# Training / seeding scripts (write to models/ and stores/, both gitignored)
python scripts/train_detection.py --epochs 5             # Faster R-CNN on roboflow_coco
python scripts/train_severity.py --epochs 5              # ResNet-50 on severity_folder
python scripts/seed_duplicate_index.py                   # known-source pool from the 3 datasets
python scripts/seed_precedent_store.py                   # SYNTHETIC cold-start (not real history)
```

`data/` is gitignored (raw datasets are large and reproduced/downloaded separately) — it must
exist locally with the three raw dataset folders for `real_data`-marked tests and for
`insurance-ingest` to find anything. Override its location with `$INSURANCE_DATA_ROOT` or
`--data-root`.

## Architecture

### Ingestion layer (`src/insurance_pipeline/ingestion/`) — implemented

Three car-damage datasets live under `data/` in **three different on-disk formats**. The
ingestion layer normalizes every image into one `UnifiedSample` dataclass
(`schema.py`) so nothing downstream ever touches a raw layout:

| Source key | Folder | Format | Labels |
|---|---|---|---|
| `roboflow_coco` | `Car Damages Kaggle.v1i.coco` | COCO detection | 8 damage types (Dent, Scratch, ...) |
| `vehide_archive` | `archive (1)` | 2 COCO files/split | generic "damage" boxes + 5 parts (door, hood, ...) |
| `severity_folder` | `data3a` | ImageFolder | minor/moderate/severe (image-level, no boxes) |

Key structural points:
- **`config.SOURCES`** is the single registry of loaders — one `SourceSpec` per source key,
  driving both `load_all()` and CLI `--sources` validation. Adding a fourth dataset later is one
  registry entry, not a scattered change.
- **`Detection.category_domain`** (`damage_type` | `part` | `damage`, from `constants.py`) is
  load-bearing: it's what keeps a damage-type box from being confused with a part box when a
  single VehiDE image carries both. Never stringly-type around it.
- **Disjoint label spaces — do not pool.** Severity labels (`severity_folder`) and detection
  labels (the two COCO sources) never co-occur on the same image; they're different tasks on
  different images. Same for damage-type boxes (Roboflow, 8-way) vs. generic damage boxes
  (VehiDE, class-agnostic) — different taxonomies, not mergeable.
- **Roboflow images are augmented 3x per source photo** (rotation/brightness). Split on the
  original name (`extra.name` in provenance), not the file, to avoid train/val leakage.
- **On-disk split names are normalized**: `valid`→`val`, `training`/`validation`→`train`/`val`.
  `severity_folder` has no test split; `vehide_archive/test` and `archive (1)/img` are unlabeled
  pools (`has_damage=None`) — inference/demo only, never training ground truth.
- Counts are **regression-locked**: `tests/test_real_data.py` asserts exact totals (3,825
  samples / 24,161 boxes / 0 missing files) against the real `data/` tree. The fast fixture suite
  (`pytest -m "not real_data"`) exercises loader logic against `tests/fixtures/mini_data`, a tiny
  hand-built dataset mirroring all three real layouts — use it as the template when adding
  fixtures for new loader behavior.
- Full dataset schemas, exact counts, and gotchas: `.claude/skills/data_ingestion/references/datasets.md`.
- The `data_ingestion` skill (`.claude/skills/data_ingestion/SKILL.md`) is the fuller usage guide
  — read it before writing code that touches raw dataset files directly.

Module layout: `schema.py` (the `UnifiedSample`/`Detection`/`TaskLabels` dataclasses) →
`loaders/{roboflow,vehide,severity}.py` (one per source, each yields `UnifiedSample`) →
`config.py` (registry + `load_all`) → `manifest.py` (JSONL read/write) → `stats.py`
(aggregation) → `cli.py` (argparse, presentation only — logic lives in `manifest.py`/`stats.py`).

### Claim pipeline (`src/insurance_pipeline/claim/`) — implemented

Built on top of ingestion per `ARCHITECTURE.md`: a `Claim` bundle (photos + `ClaimForm` +
optional documents) flows through pre-checks → per-image perception → precedent retrieval →
per-claim consistency check → aggregation → transparent `RoutingPolicy` scoring → `ClaimAssessment`
→ append-only audit record (`orchestrator.assess()` is the single entry point). `Detection` from
`ingestion.schema` is reused verbatim — never redefined.

Four constraints from `SCOPE.md` §6 override every other design decision: **explainable**,
**auditable**, **human owns every final decision** (no autonomous approve/reject), and **fails
safe toward human review** (uncertainty, missing evidence, or a hard fraud signal routes to a
person, never to an automated verdict). `None`/`[]` on a decision-relevant field biases toward
review; stages emit signals, never recommendations — only `policy.decide()` produces one.

Key structural points:
- **`config.STAGES`** is the registry (mirrors `ingestion.config.SOURCES`): one `StageSpec` per
  stage key, each with a `factory(StageContext) -> Stage` and an `available()` probe. Detection/
  severity fall back to a dependency-free `NullDetector`/absence when no trained checkpoint
  exists; consistency needs a live `OPENAI_API_KEY`; tamper is always available (deterministic).
  `StageContext` carries claim-specific construction context (`claim_id` for duplicate self-
  exclusion, `incident_date` for the tamper EXIF check) without growing every factory's signature.
- **`PrecedentStage` is not in `STAGES`** — it exposes `search()`, not `run()` (a different kind
  of per-claim context, not a verdict stage), so it's built via `config.build_precedent_stage()`
  and passed to `assess()` as its own parameter.
- **Provenance-safe splitting** (`claim/data.py`): Roboflow's 3x-per-photo augmentation means a
  naive split leaks train/eval; `split_by_provenance()` groups by the original source-photo name
  (recovered from the raw COCO `extra.name` field — never added to `ingestion.schema`, since
  ingestion is never modified) before any split is drawn.
- **`RoutingPolicy.decide()`** (`policy.py`) is a pure function: named signals → a score via
  per-signal weights (`signal_weights`/`conflict_weights`) → an ordered fail-safe override list
  evaluated *after* scoring (precheck failure → stage failure → hard signal → undecidable
  consistency → low confidence → only then can the score pick approve/reject). Confidence is
  **distance from the neutral midpoint** (`abs(score - 0.5) * 2`), not the raw score — using the
  raw score as confidence would make `reject` unreachable whenever `reject_score <
  confidence_floor` (the common case). Thresholds require business/regulatory sign-off (§9.8) —
  never treat the defaults in `policies/v0-placeholder.json` as real.
- **Precedent retrieval is a soft signal, never a verdict** (`precedent.py`, ARCHITECTURE §4.9):
  CLIP's joint image-text space retrieves historical adjudicated claims by photo *and* form text;
  the only write path is `insurance-claim precedent record` (the human-decision feedback loop).
  An empty store degrades gracefully — verified by test, never errors the claim.
- **Consistency is provider-agnostic** (`consistency.py`'s `ConsistencyClient` protocol):
  `consistency_openai.OpenAIConsistencyClient` is the live backend today;
  `consistency_claude.ClaudeConsistencyClient` is a documented stub for the ARCHITECTURE-named
  `claude-opus-4-8` (see ARCHITECTURE.md §10 errata). A `true` agreement flag with no valid photo
  citation is demoted to `None` — hallucinated-agreement mitigation.
- Model artifacts (`models/`) and runtime stores (`stores/`) are both gitignored, reproduced
  locally via the training/seeding scripts; resolution mirrors `resolve_data_root`
  (`$INSURANCE_MODELS_ROOT`/`$INSURANCE_STORES_ROOT` env vars).

Module layout: `schema.py` (data contracts) → `stages.py` (`PerImageStage`/`PerClaimStage`
protocols) → `config.py` (registry) → `orchestrator.py` (`assess()`) → `policy.py` (scoring) →
`audit.py` (JSONL) → `detect.py`/`severity.py`/`consistency*.py`/`duplicate.py`/`tamper.py`/
`precedent.py` (one per capability) → `data.py` (training-data assembly) → `eval/` (per-capability
+ end-to-end harnesses) → `cli.py`/`__main__.py` (`insurance-claim`) → `api.py` (FastAPI HTTP
surface — same delegation-only principle as `cli.py`; requires the `api` extra).

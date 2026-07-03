---
name: data-ingestion
description: Load the project's car-damage datasets into one unified record schema. Use whenever you need to read, count, split, or feed the images/annotations under data/ (Roboflow COCO, VehiDE archive, or data3a severity folders) to any downstream task — EDA, training, evaluation, or the claim-verification pipeline. Start here before touching raw dataset files.
---

# Data Ingestion (Multimodal Insurance Claim Verification)

## What this skill does

The `data/` directory holds **three car-damage datasets in three different on-disk
formats**. This skill normalizes all of them into a single `UnifiedSample` record so
downstream code (EDA, model training, the verification pipeline) never has to know
which raw layout a sample came from.

The ingestion logic lives in the installable package **`insurance_pipeline.ingestion`**
(`src/insurance_pipeline/ingestion/`), tested and used by the whole pipeline. Install once
from the repo root:

```bash
pip install -e ".[images]"   # core is stdlib-only; the images extra (Pillow) enables --read-sizes
```

| Source key | Folder | Format | Feeds SCOPE capability |
|---|---|---|---|
| `roboflow_coco` | `Car Damages Kaggle.v1i.coco` | COCO detection, 8 damage types | Damage detection & type ID |
| `vehide_archive` | `archive (1)` | 2 COCO files/split: damage + 5 parts | Damage localization + part ID |
| `severity_folder` | `data3a` | ImageFolder: minor/moderate/severe | Severity band (minor/moderate/severe) |

Totals: **3,825 images**, **24,161 detection boxes**. All exterior vehicle damage —
matching v1 scope. See `references/datasets.md` for full schemas, counts, and gotchas.

## When to use

- Before any EDA, training, or evaluation that reads the raw datasets.
- When you need a consistent train/val/test split across heterogeneous sources.
- When building the claim-verification pipeline and need labeled damage/severity data.

## Instructions

### Step 1: Understand the unified schema
Every image becomes one `UnifiedSample` (defined in
[`src/insurance_pipeline/ingestion/schema.py`](../../../src/insurance_pipeline/ingestion/schema.py)):

```
sample_id     "<source>/<split>/<file>"     globally unique
source        roboflow_coco | vehide_archive | severity_folder
split         train | val | test            (canonical; "valid"/"validation" normalized)
image_path    absolute path on disk
width,height  ints (None for unlabeled images unless --read-sizes)
labels        has_damage: bool|None         (None = unlabeled)
              severity:   minor|moderate|severe|None
              damage_types: [Dent, Scratch, ...]   distinct, sorted
              parts:        [door, hood, ...]       distinct, sorted
detections    list of { bbox_xywh, category, category_domain, area, iscrowd, has_segmentation }
              category_domain distinguishes "damage_type" vs "part" vs "damage"
provenance    source-specific tracing info
```

`bbox_xywh` is COCO `[x, y, width, height]` in pixels. `category_domain` is the key
that keeps a damage-type box from being confused with a part box when a record carries
both (VehiDE images do).

### Step 2: Explore before committing
```bash
insurance-ingest stats                        # counts per source/split/label
insurance-ingest peek --n 2                   # sample records as JSON
insurance-ingest --sources vehide_archive peek --n 1
```
`--sources` takes a comma-separated subset, e.g. `--sources roboflow_coco,severity_folder`.
(`python -m insurance_pipeline.ingestion <cmd>` is equivalent to `insurance-ingest <cmd>`.)

### Step 3: Load in Python (preferred for pipelines)
```python
from insurance_pipeline.ingestion import load_all, load_severity_folder

for s in load_all():                 # yields UnifiedSample across all sources
    if s.labels.severity == "severe" and s.split == "train":
        ...  # s.image_path, s.detections, s.labels
```
`load_all(data_root=None, sources=[...], read_sizes=False)` is a generator — it streams,
so it is safe on the full set. `data_root=None` auto-resolves (`$INSURANCE_DATA_ROOT`, then
`<cwd>/data`). Per-source loaders (`load_roboflow_coco`, `load_vehide_archive`,
`load_severity_folder`), `write_manifest`/`read_manifest`, and `collect_stats` are also exported.

### Step 4: Materialize a manifest (for reproducible training)
```bash
insurance-ingest manifest --out data/unified_manifest.jsonl --read-sizes
```
One JSON record per line — easy to load into pandas, a torch `Dataset`, or to diff/version.

### Step 5: Respect task boundaries when consuming
- **Severity model** → filter `source == "severity_folder"` (only source with a severity label).
- **Damage-type detection** → `roboflow_coco` (8-class boxes); VehiDE adds generic damage + parts.
- **Part localization** → `vehide_archive`, `category_domain == "part"`.
- Do **not** pool severity labels with detection labels — they are disjoint tasks on
  disjoint images. The unified schema keeps them together for convenience, not to merge.

## Notes & guardrails
- Core is stdlib-only; Pillow (the `images` extra) is optional and used only for
  `--read-sizes` on `data3a`.
- `data_root` auto-resolves: explicit `--data-root` → `$INSURANCE_DATA_ROOT` → `<cwd>/data`
  → repo-relative fallback. Override with `--data-root` if the data moves.
- Counts are regression-locked: `tests/test_real_data.py` asserts the exact totals
  (3,825 samples / 24,161 boxes / 0 missing) against the real `data/` tree, and the fast
  fixture suite (`pytest -m "not real_data"`) guards loader logic without the full dataset.
- Roboflow images are 640×640 and augmented (rotation/brightness) — 3 versions per source
  image. De-dup by the original name (`extra.name`) if you need unique source photos; see
  `references/datasets.md`.
- `vehide_archive/test` (8 imgs) and the `archive (1)/img` pool are unlabeled — `has_damage`
  is `None`. Use only for inference/demo, never as training ground truth.

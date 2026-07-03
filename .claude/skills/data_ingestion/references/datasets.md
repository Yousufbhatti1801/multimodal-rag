# Dataset reference

Detailed schemas, counts, and gotchas for the three raw datasets under `data/`.
Verified against the actual files on 2026-07-03. Counts below are exact and are
regression-locked by `tests/test_real_data.py` (run `pytest` with `data/` present).

---

## 1. `roboflow_coco` — `Car Damages Kaggle.v1i.coco`

Roboflow export of the "Car Damages Kaggle" dataset. **Damage-type object detection.**

- **Layout:** `train/`, `valid/`, `test/`, each with images + one `_annotations.coco.json`.
- **Splits (images):** train 1953, valid 122, test 41 → **2116 total**.
- **Images:** 640×640, JPG. Auto-oriented (EXIF stripped), resized (stretch).
  Augmented into **3 versions per source image** (rotation ±15°, brightness ±15%).
  Original filename is in each image's `extra.name` field — use it to de-duplicate to
  ~705 unique source photos if needed.
- **Categories (COCO `category_id` → name):**
  - `0` `car-damages` — placeholder supercategory (`supercategory: "none"`); **never used
    by annotations**. The loader skips it.
  - `1` Broken part · `2` Corrosion · `3` Cracked · `4` Dent · `5` Flaking ·
    `6` Missing part · `7` Paint chip · `8` Scratch
- **Annotations:** 22,018 boxes with `bbox` (xywh), `area`, `segmentation` (polygon),
  `iscrowd`. Box counts: Broken part 1730, Dent 1641, Scratch 1355, Missing part 1131,
  Paint chip 717, Flaking 280, Corrosion 263, Cracked 183.
- **License:** CC BY 4.0. Source: universe.roboflow.com/ai-proyect/car-damages-kaggle.

Maps to SCOPE §3.3 "Damage detection & localization" + damage-type description.

---

## 2. `vehide_archive` — `archive (1)`

The VehiDE-style dataset. **Two COCO annotation files per split** describe the *same*
images from two angles, plus loose unlabeled image pools.

- **Layout:**
  - `train/` — images + `COCO_train_annos.json` (damage) + `COCO_mul_train_annos.json` (parts)
  - `val/` — images + `COCO_val_annos.json` + `COCO_mul_val_annos.json`
  - `test/` — 8 images, **no annotations**
  - `img/` — 70 images, a loose pool (superset-ish), **no annotations**
- **Splits (annotated images):** train 59, val 11. Plus 8 unlabeled test = **78 emitted**.
- **Images:** ~1024×1024, JPG.
- **`COCO_*_annos.json` (single class):** `1` `damage` (supercategory `part`). ~140 boxes/train.
- **`COCO_mul_*_annos.json` (parts):** `1` headlamp · `2` rear_bumper · `3` door ·
  `4` hood · `5` front_bumper. Box counts (train+val): headlamp 57, door 41,
  front_bumper 37, hood 31, rear_bumper 27.
- **Loader behavior:** merges both files **by `file_name`** onto one `UnifiedSample`, so a
  record can hold `category_domain: "damage"` boxes *and* `category_domain: "part"` boxes.
  `provenance.annotation_files` lists which files contributed.

Maps to SCOPE §3.3 damage localization + part identification (useful for describing
*where* on the vehicle the exterior damage is).

⚠️ Small dataset (70 annotated). Best for localization fine-tuning / eval, not primary training.

---

## 3. `severity_folder` — `data3a`

**Severity classification** in torchvision `ImageFolder` layout — the only source with a
severity label, and the direct match for SCOPE §3.3 "Severity estimate (minor/moderate/severe)".

- **Layout:** `training/`, `validation/`, each with `01-minor/`, `02-moderate/`, `03-severe/`.
- **Class-folder → canonical band:** `01-minor`→`minor`, `02-moderate`→`moderate`, `03-severe`→`severe`.
- **Counts:**
  | split | minor | moderate | severe | total |
  |---|---|---|---|---|
  | training | 452 | 463 | 468 | 1383 |
  | validation | 82 | 75 | 91 | 248 |
  | **total** | **534** | **538** | **559** | **1631** |
- Well balanced across classes. Images are JPG/JPEG of varied sizes; dims read only with
  `--read-sizes` (needs Pillow) to keep default ingestion dependency-free and fast.
- **No bounding boxes** — image-level label only. `detections` is always empty.

---

## Split naming

On-disk names are normalized to canonical splits in the unified schema:

| source | on disk | canonical |
|---|---|---|
| roboflow_coco | train / valid / test | train / val / test |
| vehide_archive | train / val / test | train / val / test |
| severity_folder | training / validation | train / val |

`severity_folder` has no test split. `roboflow_coco`/`vehide_archive` test splits exist;
vehide test is unlabeled.

## Cross-dataset cautions

- **Disjoint label spaces.** Severity (data3a) and detection categories (the two COCO sets)
  never co-occur on the same image. Train separate heads/models; don't pool labels.
- **Duplication within Roboflow.** 3 augmented copies per source image inflate counts and
  can leak across a naive random split — split on the original `extra.name`, not the file.
- **Class taxonomy differs.** Roboflow's fine 8-way damage types vs VehiDE's single
  "damage" class are not directly mergeable; treat VehiDE damage boxes as class-agnostic.
- **Unlabeled pools** (`vehide_archive/test`, `archive (1)/img`) have `has_damage=None` —
  inference/demo only.

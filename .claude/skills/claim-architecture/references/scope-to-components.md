# SCOPE capability → component map

Starting map from SCOPE §3.3 capabilities to pipeline components. Adapt it — this is a
scaffold for the design, not a fixed answer. Every row must trace to an in-scope capability.
Inputs are drawn from the `Claim` payload (photos, form, documents) and the per-image
`UnifiedSample` produced by ingestion.

| # | SCOPE capability | Inputs | Recommended approach | Supporting data (exists?) |
|---|---|---|---|---|
| 1 | Damage detection & localization | photo(s) | Specialized detector (COCO boxes) or VLM-assisted describe+locate. Emit boxes + damage type + part. | ✅ `roboflow_coco` (8 damage types), `vehide_archive` (damage + 5 parts) |
| 2 | Severity estimate (minor/moderate/severe) | photo(s), damage boxes | Image classifier on the severity dataset; band only, **never a payout figure** (SCOPE §4.3) | ✅ `severity_folder` (data3a) — disjoint images from detection |
| 3 | Cross-modal consistency check | photos + claim form (damage type, date, location, amount) + documents | VLM reasoning: does the photo evidence match the written description / date / location / damage type? Output agreement flags + rationale | ⚠️ No labeled consistency pairs — rules + VLM judgment; needs an eval set |
| 4 | Duplicate / reuse detection | photo(s) | Perceptual hash + embedding similarity against a claim-image store and known-source index | ⚠️ Build the index; no labels needed, but needs a corpus to compare against |
| 5 | Manipulation / tampering signals | photo(s), EXIF | EXIF/consistency heuristics + AI-generated/edited-image detector; **signal, not verdict** | ⚠️ No in-repo labels — external model / research risk |
| 6 | Recommendation (`approve`/`review`/`reject`) + confidence + reasons | all component outputs | Transparent scoring/policy layer (not an opaque model); emits reasons + confidence | N/A — decision logic, validated by end-to-end eval |
| 7 | Adjuster review output / API | `ClaimAssessment` | Structured output with evidence + reasoning attached; API/interface delivery | N/A |
| 8 | Audit log | every assessment | Append-only record per SCOPE §3.4/§6 (traceable, compliant) | N/A |

## Notes that shape the design

- **Disjoint tasks (critical):** severity, damage-type detection, and part localization live
  on **different images** across the three sources. Train/evaluate them as separate models;
  do not pool their labels. (See data-ingestion Step 5.)
- **Unlabeled data** (`vehide_archive/test`, the `archive (1)/img` pool) is for
  inference/demo only — never ground truth.
- **VLM vs. specialized CV:** detection and severity have labeled data → favor specialized
  models with measurable precision/recall (SCOPE §2 requires thresholds before go-live). The
  consistency and reasoning-heavy steps favor a VLM (Claude). Decide per capability; justify
  by data availability + explainability, not novelty. Consult the **claude-api** skill for
  model choice.
- **Fail-safe:** capabilities 3–5 are *signals*. A hard tamper/duplicate hit or low
  confidence anywhere must route the claim to human review, never to auto-reject/approve.
- **Explainability over accuracy-at-all-costs:** the recommendation layer (row 6) must be
  inspectable — an adjuster and a regulator have to follow *why*. Prefer transparent scoring
  with named contributing signals over a black-box aggregator.

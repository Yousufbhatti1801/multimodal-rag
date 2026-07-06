# Architecture — Multimodal Insurance Claim Verification (v1)

> Design document for the claim-verification pipeline built **on top of** the existing
> `insurance_pipeline.ingestion` layer. Traces to `SCOPE.md`. This is a design — component
> contracts, data flow, and rationale — not implementation code.

## 1. Overview

This system helps a claims team verify **exterior vehicle-damage** insurance claims. It consumes
a claim bundle — N damage photos, a structured claim form, and optional supporting documents
(police report, repair estimate) — and produces a single output for a human adjuster: a
recommendation of **`approve` / `needs human review` / `reject`**, a confidence score, and a list
of human-readable reasons with evidence attached. A claim flows through per-image perception
(damage detection, severity band, tamper and duplicate signals), a per-claim cross-modal
consistency check, a transparent scoring/routing layer, and finally an adjuster-facing output plus
an append-only audit record. The design is bound by four SCOPE §6 constraints that override every
other consideration: it is **explainable**, **auditable**, the **human owns every final decision**,
and it **fails safe toward human review** — any uncertainty, missing evidence, or hard fraud signal
routes the claim to a person rather than to an automated approve/reject.

## 2. Scope anchors

### In-scope capabilities delivered (SCOPE §3.3) → component

| SCOPE §3.3 capability | Component (§4) |
|---|---|
| Cross-modal consistency check | §4.3 Consistency Check (Claude VLM) |
| Damage detection & localization | §4.1 Damage Detection |
| Severity estimate (minor/moderate/severe) | §4.2 Severity Estimate |
| Duplicate / reuse detection | §4.4 Duplicate Detection |
| Basic manipulation / tampering signals | §4.5 Tamper Signals |
| Recommendation (`approve`/`review`/`reject`) + confidence + reasons | §4.6 Recommendation Layer |
| Adjuster review interface / API output | §4.7 Adjuster Output |
| Audit log of every assessment | §4.8 Audit Log |

### Explicit exclusions honored (SCOPE §4)

- **No autonomous approval or payout** — the system only recommends; a human confirms (§4.3).
- **No monetary valuation** — severity is a *band* (minor/moderate/severe), never a repair cost or
  settlement figure (§4.3).
- **No interior / structural / total-loss determination** — exterior surface damage only (§4.1).
- **No video or audio** — still photos only (§4.4).
- **No non-English claims/documents** — English text only (§4.4).
- **No new claimant intake portal** and **no deep core-system integration** — v1 emits an
  assessment; delivery/integration is a separate workstream (§4.5).

### Assumptions & open questions (SCOPE §5, §8)

- **§8.1 resolved:** v1 is **vehicle exterior only** (all three datasets are car-damage). Property
  exterior is deferred to §7 future phases.
- Assumed (§5): reasonable-quality photos arrive via existing channels; a human reviews every
  decision; historical/ground-truth data exists to build and validate models; legal/privacy sign-off
  precedes processing real claimant data.
- Carried to §9 (materially unresolved): §8.2 accuracy/precision thresholds for go-live, §8.3
  target auto-triage rate & handling-time reduction, §8.4 downstream systems the output feeds,
  §8.5 confirmed regulatory requirements.

## 3. Data contracts

`UnifiedSample` (ingestion) is **per-image** and is consumed unchanged. A *claim* is a bundle the
ingestion layer never modeled, so the pipeline adds two records as its spine. These live in a new
module (`src/insurance_pipeline/claim/schema.py`, created in a later scaffolding step) and mirror
the ingestion style: `from __future__ import annotations`, `@dataclass`, `to_dict`/`from_dict`.

### `Claim` (input)

```
Claim
  claim_id        : str                     # globally unique
  photos          : list[ClaimPhoto]        # ≥1; each photo drives per-image perception
  form            : ClaimForm               # structured claim data
  documents       : list[Document]          # optional; [] if none
  received_at     : str                     # ISO-8601 timestamp

ClaimPhoto
  image_path      : str                     # absolute path on disk
  exif            : dict[str, Any] | None    # None if not extractable / stripped
  # Bridge to ingestion: each ClaimPhoto is fed to perception the same way
  # ingestion yields one UnifiedSample per image. Claim is the per-bundle wrapper.

ClaimForm
  policy_number      : str
  incident_date      : str                  # ISO-8601
  location           : str
  description         : str                 # claimant's free-text account (English)
  claimed_amount      : float | None         # None if not provided; used for cross-check only
  vehicle_details     : dict[str, Any]       # make/model/year/etc.
  damage_type_claimed : str | None           # e.g. "dent", "scratch"; None if unstated

Document
  doc_type        : str                     # "police_report" | "repair_estimate" | ...
  text            : str                     # parsed text (v1: text context, not deep interp.)
```

### `ClaimAssessment` (output)

```
ClaimAssessment
  claim_id        : str
  audit_id        : str                     # links to the append-only audit record
  policy_version  : str                     # RoutingPolicy version applied (§6)
  per_image       : list[ImageFinding]      # one per ClaimPhoto
  consistency     : ConsistencyResult
  fraud_signals   : list[str]               # named hard/soft signals surfaced claim-level
  severity_band   : str | None               # claim-level roll-up: minor|moderate|severe|None
  recommendation  : str                     # "approve" | "review" | "reject"
  confidence      : float                   # 0.0–1.0
  reasons         : list[str]               # human-readable; each tied to a named signal
  evidence_links  : list[EvidenceLink]      # image + box references backing each reason
  precedents      : list[PrecedentHit]      # §4.9 — retrieved historical claims, context only

ImageFinding
  image_path      : str
  detections      : list[Detection]         # reuse ingestion.schema.Detection (box+type+part+domain)
  severity_band   : str | None               # minor|moderate|severe|None
  tamper_signals  : list[str]               # [] if none; names, not a verdict
  duplicate_hits  : list[DuplicateHit]      # [] if none

ConsistencyResult
  agreement_flags : dict[str, bool]          # e.g. {"damage_type": True, "date": False, ...}
  rationale       : str                     # VLM's human-readable explanation
  overall_consistent : bool | None           # None if VLM could not decide → routes to review

DuplicateHit
  matched_claim_id : str | None              # None if matched a known-source index, not a claim
  similarity       : float
  method           : str                     # "phash" | "embedding"

EvidenceLink
  image_path      : str
  bbox_xywh       : list[float] | None        # None for whole-image signals
  signal          : str                       # which reason this evidence supports

PrecedentHit                                  # §4.9 — signal/context, never a verdict
  matched_claim_id : str
  similarity        : float                    # fused image+text similarity, 0.0-1.0
  final_decision    : str                      # the past claim's human-decided outcome
  rationale         : str                      # one-line: why this precedent was retrieved
```

Nullability rule of thumb: `None`/`[]` means "unknown / not applicable" and, where it concerns a
decision-relevant signal, biases toward **review** (fail-safe, §6). `Detection` is reused verbatim
from `insurance_pipeline.ingestion.schema` — no schema change to ingestion.

## 4. Components

Source map: `.claude/skills/claim-architecture/references/scope-to-components.md`. Each component
below states **purpose · SCOPE capability · inputs→outputs · approach & why · data · dependencies ·
risks.** Perception (1, 2) uses **specialized CV models** because labeled data exists and SCOPE §2
requires measurable precision/recall before go-live; the reasoning-heavy consistency step (3) uses
a VLM. Components 3–5 are **signals, not verdicts** — they can only push a claim toward review.

### 4.1 Damage Detection & Localization
- **Purpose / capability:** identify and localize visible exterior damage (SCOPE §3.3 detection).
- **Inputs → outputs:** `ClaimPhoto.image_path` → `list[Detection]` (bbox + damage type + part +
  `category_domain`).
- **Approach & why:** specialized object detector (COCO-style). Labeled data exists → measurable
  precision/recall (§2); auditable and cheap at inference vs. a VLM.
- **Data:** ✅ `roboflow_coco` (8 damage types) + `vehide_archive` (generic damage + 5 parts).
  Damage-type and part detection are **separate heads on disjoint images** — do not pool.
- **Dependencies:** ingestion loaders; model artifact store.
- **Risks:** Roboflow images are augmented (3 versions/source) — de-dup by source name when
  training to avoid train/val leakage.

### 4.2 Severity Estimate
- **Purpose / capability:** rough severity band to support triage (SCOPE §3.3 severity).
- **Inputs → outputs:** `ClaimPhoto.image_path` (+ optional damage boxes) → `severity_band ∈
  {minor, moderate, severe}`.
- **Approach & why:** image classifier trained **only** on the severity dataset. **Band only —
  never a monetary/payout figure** (SCOPE §4.3).
- **Data:** ✅ `severity_folder` (data3a) — **disjoint images from detection; never pool the
  labels** (data-ingestion Step 5).
- **Dependencies:** ingestion `load_severity_folder`.
- **Risks:** class balance across minor/moderate/severe; validate per-class recall.

### 4.3 Cross-Modal Consistency Check
- **Purpose / capability:** does the photo evidence match the written description, date, location,
  and claimed damage type? (SCOPE §3.3 consistency).
- **Inputs → outputs:** photos + `ClaimForm` + `Document.text` → `ConsistencyResult` (agreement
  flags + rationale + `overall_consistent`).
- **Approach & why:** **Claude Opus 4.8 VLM** (`claude-opus-4-8`) — reasoning over image + text is
  exactly what a VLM is for, and no labeled data exists to train a specialized model. Output is
  constrained with **structured output** (`output_config.format` json_schema, or
  `client.messages.parse()`) so the result is a typed `ConsistencyResult`, not free text. Images
  passed as base64/URL image blocks. Rules handle the deterministic checks (EXIF date vs.
  `incident_date`); the VLM handles the judgment (does this photo *show* the described damage?).
- **Data:** ⚠️ **no labeled consistency pairs** — the pipeline needs a hand-built eval set to
  measure this component against §2 thresholds. **Data-gap risk.**
- **Dependencies:** Claude API; §4.1 detections as context.
- **Risks:** VLM cost/latency per claim; hallucinated agreement — mitigate by requiring the VLM to
  cite which photo/region supports each flag and routing `overall_consistent is None` to review.

### 4.4 Duplicate / Reuse Detection
- **Purpose / capability:** detect images reused across claims or lifted from known sources
  (SCOPE §3.3 duplicate).
- **Inputs → outputs:** `ClaimPhoto.image_path` → `list[DuplicateHit]`.
- **Approach & why:** perceptual hash (fast exact/near-dup) + embedding similarity (visual
  near-dup) against a **claim-image store** and a **known-source index**. Signal, not verdict — a
  hard hit routes to review.
- **Data:** ⚠️ no labels needed, but the **corpus/index must be built and grown** over time.
- **Dependencies:** persistent image store; embedding model.
- **Risks:** cold-start (empty corpus finds nothing); legitimate re-submission of the same claim's
  photos must not read as fraud — key the store by claim.

### 4.5 Manipulation / Tampering Signals
- **Purpose / capability:** flag likely edited or AI-generated images (SCOPE §3.3 tampering).
- **Inputs → outputs:** `ClaimPhoto.image_path` + `exif` → `tamper_signals: list[str]`.
- **Approach & why:** EXIF/consistency heuristics (missing/altered metadata, timestamp vs. claim
  date) + an AI-generated/edited-image detector. **Signal, not verdict** — any hard hit forces
  review (§6).
- **Data:** ⚠️ **no in-repo labels** — depends on an external/third-party model. **Riskiest
  component; research spike (§8).**
- **Dependencies:** external tamper/AIGC detector; EXIF parser.
- **Risks:** false positives on legitimately edited (cropped/rotated) photos; keep it advisory and
  never auto-reject on it.

### 4.6 Recommendation Layer
- **Purpose / capability:** combine all signals into `approve`/`review`/`reject` + confidence +
  reasons (SCOPE §3.3 recommendation).
- **Inputs → outputs:** all component outputs → `recommendation`, `confidence`, `reasons`.
- **Approach & why:** **transparent scoring/policy over named signals** — an inspectable rule/score
  layer an adjuster and a regulator can follow, **not an opaque aggregator** (SCOPE §6). Explored
  in §6.
- **Data:** N/A — decision logic, validated by end-to-end eval (§7).
- **Risks:** thresholds are business/regulatory decisions, not engineering constants (§8.2).

### 4.7 Adjuster Output / API
- **Purpose / capability:** deliver results with evidence + reasoning attached (SCOPE §3.3 output).
- **Inputs → outputs:** `ClaimAssessment` → structured API/interface payload.
- **Approach:** serialize `ClaimAssessment` (already carries reasons + `evidence_links`). v1 emits
  the assessment; it does not integrate with core policy/payment systems (SCOPE §4.5).

### 4.8 Audit Log
- **Purpose / capability:** append-only record of every automated assessment (SCOPE §3.4/§6).
- **Inputs → outputs:** every `ClaimAssessment` → one immutable audit record (`audit_id`,
  `policy_version`, component outputs, timestamp).
- **Approach:** append-only store; written on every run, including failures.

### 4.9 Precedent Retrieval (Multimodal RAG)

*Added post-v1-draft — not in the original component list; user-requested to ground the
consistency check and decision layer in retrieved historical precedent.*

- **Purpose / capability:** index historical, adjudicated claims (photos + form text + the human
  adjuster's final decision) and, at assessment time, retrieve the k most similar past claims as
  grounding context — not a new SCOPE §3.3 capability, but a cross-cutting enrichment of 4.3 and
  4.6.
- **Inputs → outputs:** `ClaimForm.description` + `ClaimPhoto` images → `list[PrecedentHit]`
  (`matched_claim_id`, fused similarity, the precedent's `final_decision`, a one-line rationale).
- **Approach & why:** CLIP (ViT-B/32) gives one model a **joint image-text embedding space**, so a
  claim can be retrieved by its photos *and* by its form description without two separate indexes.
  Fused similarity = the average of the text-embedding and mean-image-embedding cosine similarities
  (whichever modalities are present on both sides — no bogus zero when a claim has no photos yet).
  Reuses the §4.4 embedding infrastructure (same CLIP model, same `sqlite3` persistence pattern).
  **Signal + context, never a verdict:** precedents are passed to the consistency VLM as background
  only (the VLM is explicitly instructed to cite this claim's own evidence, never a precedent, for
  any agreement flag) and contribute a soft signal to the decision layer (§6) — `approve`/`reject`
  still requires the RoutingPolicy bar regardless of what precedent suggests.
- **Data contract addition:** `ClaimAssessment.precedents: list[PrecedentHit]` (additive; existing
  fields unchanged). `PrecedentHit = {matched_claim_id: str, similarity: float, final_decision: str,
  rationale: str}`.
- **Human-decision feedback loop (§6 addition):** the precedent store's *only* write path is
  `insurance-claim precedent record --claim-id X --decision <approved|rejected|review>` — run by
  the process around the human adjuster after they decide. This is the one place a human decision
  re-enters the system as data, closing the loop between machine-assisted review and outcomes.
- **Data:** ⚠️ **no real adjudicated history exists yet** (cold start). Seeded for demos/eval with
  clearly-flagged **synthetic** precedents derived from `severity_folder` via a simple
  severity→decision rule (`scripts/seed_precedent_store.py`) — never presented as real adjuster
  judgment.
- **Dependencies:** §4.4's embedding model/store pattern; no new dependency.
- **Risks:** cold start (mitigated by synthetic seeding + a query against an empty store returning
  `[]` rather than failing the claim — verified by test); precedent bias (retrieved decisions are
  context only, gated by the policy layer, and a Phase 8 ablation eval measures with-vs-without
  impact); privacy — the store persists past claim text/photo paths and decisions, so it inherits
  the §7 access-control/retention constraints; only what retrieval needs is stored (no raw images
  copied into the store, only embeddings + paths).

## 5. Orchestration & data flow

A **modular stage interface** (each stage: typed input → typed output, independently runnable and
evaluable — mirroring the clean separation of the ingestion loaders) lets any component be swapped
or benchmarked in isolation. Per-image perception parallelizes across a claim's photos;
consistency, aggregation, and decision are per-claim (they need the whole bundle).

```
                          ┌─────────────────────────────────────────────┐
   Claim (bundle)         │  PRE-CHECKS (per-claim)                      │
   ─────────────────────▶ │  form complete? photos present? English?     │──┐ missing → review
                          └─────────────────────────────────────────────┘  │
                                          │                                 │
              ┌───────────────────────────┴───────────── per photo ────────┼──────────┐
              ▼                    ▼                    ▼                    ▼          │
      ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐        │
      │ 4.1 Detection│   │ 4.2 Severity │   │ 4.5 Tamper   │   │ 4.4 Duplicate│  (∥)   │
      └──────┬───────┘   └──────┬───────┘   └──────┬───────┘   └──────┬───────┘        │
             └──────────────────┴─────────┬────────┴──────────────────┘                │
                                          ▼  ImageFinding[] (per-claim)                 │
                          ┌─────────────────────────────────────────────┐              │
                          │  4.3 CONSISTENCY CHECK (per-claim, VLM)      │              │
                          │  photos + form + docs → ConsistencyResult    │              │
                          └───────────────────┬─────────────────────────┘              │
                                              ▼                                         │
                          ┌─────────────────────────────────────────────┐              │
                          │  AGGREGATION → collate all signals           │◀─────────────┘
                          └───────────────────┬─────────────────────────┘
                                              ▼
                          ┌─────────────────────────────────────────────┐
                          │  4.6 DECISION / ROUTING (RoutingPolicy)      │
                          │  transparent score → approve|review|reject   │
                          └───────────────────┬─────────────────────────┘
                                              ▼
                    ┌─────────────────────────┴──────────────────────────┐
                    ▼                                                      ▼
            ┌───────────────┐                                    ┌────────────────┐
            │ 4.7 Adjuster  │                                    │ 4.8 Audit log  │
            │    output     │                                    │ (append-only)  │
            └───────────────┘                                    └────────────────┘
```

**Persistence/caching:** the duplicate-detection image store and the audit store are persistent;
per-image perception results are cached by image so re-runs and evaluation are cheap. Any stage that
raises → the claim is routed to review and the failure is written to the audit log (§7).

## 6. Decision & human-in-the-loop layer

The recommendation is produced by a **transparent scoring/policy layer**, not a learned black box,
so an adjuster and a regulator can follow exactly *why* (SCOPE §6). Each component contributes
**named signals** (e.g. `damage_detected`, `severity=severe`, `consistency.date=mismatch`,
`tamper=exif_missing`, `duplicate=phash_hit`, `precedent_support`/`precedent_conflict` — §4.9). The
layer combines them into a recommendation + confidence and emits a `reason` string per contributing
signal.

**Human-decision feedback loop (§4.9):** the only place a human adjuster's decision re-enters the
system as data is `insurance-claim precedent record` — writing the final decision into the
precedent store after a human has decided. No other component writes to that store from live
traffic; this keeps the loop one-directional and auditable (a human decision can inform future
retrieval, but retrieved precedent can never bypass a human decision on the current claim).

**Thresholds are configurable policy, not magic numbers.** A versioned `RoutingPolicy` object holds
the named thresholds (e.g. minimum detection confidence, consistency-agreement bar, score cutoffs
for approve vs. review). The applied `policy_version` is recorded on every `ClaimAssessment` and
audit record. **These thresholds require business/regulatory sign-off** (SCOPE §6, §8.2) — they are
not set by engineering.

**Fail-safe rules (override the score toward review):**
- Any **hard tamper signal** or **hard duplicate hit** → `review` (never auto-reject on a signal).
- **Missing evidence** (no photos, incomplete form, `overall_consistent is None`) → `review`.
- **Low overall confidence** (below the policy floor) → `review`.
- Any **component failure** → `review`.

`approve` and `reject` are only reachable when signals are clear *and* confidence clears the policy
bar; every ambiguous path resolves to a human. The system never auto-finalizes a claim.

## 7. Cross-cutting concerns

- **Explainability & audit log (SCOPE §3.4, §6):** every `ClaimAssessment` carries `reasons` tied
  to named signals and `evidence_links`; every run writes an append-only audit record with the
  `policy_version` used — the whole recommendation is reconstructable after the fact.
- **Data privacy / PII (§6):** photos and form data are claimant PII; access-control the image and
  audit stores, minimize retention, and strip/segregate PII in logs. Legal/privacy sign-off precedes
  processing real data (§5).
- **Fairness / bias (§6):** monitor recommendation and flag rates across claimant segments for
  disparate impact; the transparent scoring layer makes bias auditable per signal.
- **Evaluation strategy (§2):** each perception model is measured on its **own disjoint dataset**
  (detection & part precision/recall on `roboflow_coco`/`vehide_archive`; severity per-class recall
  on `severity_folder`); consistency needs a hand-built labeled eval set; end-to-end the
  recommendation is measured against the §2 precision/recall thresholds **before rollout**.
- **Failure / fallback (§6):** any component failure, timeout, or unparseable output → route to
  human review and log it. The system fails safe, never fails open.

## 8. Phasing / MVP

- **Walking skeleton (thin end-to-end path) first:** ingest one `Claim` → run **detection model
  only** → apply a trivial rule (has damage → route to review; nothing → route to review) → emit a
  `ClaimAssessment` → write an audit record. Proves the spine (input contract → one perception model
  → decision → output → audit) before any capability depth.
- **Then layer capabilities:** severity (§4.2) → consistency VLM (§4.3) → duplicate (§4.4) → tamper
  (§4.5) → full transparent scoring + `RoutingPolicy` (§6).
- **v1 vs deferred (SCOPE §7):** deferred = property/building exterior, interior/mechanical/
  structural, video & live inspection, automated repair-cost estimation, additional insurance lines,
  multi-language, and deep core-claims/payment integration.
- **Riskiest component, de-risked early:** **tamper/manipulation detection (§4.5)** — no in-repo
  labels and an external-model dependency. Spike it early to learn feasibility, and regardless of
  outcome keep it strictly a *signal that routes to review*, never a verdict.

## 9. Open questions & risks

| # | Item | Source | Proposed default / owner |
|---|---|---|---|
| 1 | Go-live accuracy/precision/recall thresholds | SCOPE §8.2 | Set per-component & end-to-end with the business/risk team before rollout; block go-live until agreed. |
| 2 | Target auto-triage rate & handling-time reduction | SCOPE §8.3 | Business team sets targets; measure against the walking-skeleton baseline. |
| 3 | Downstream systems the assessment feeds | SCOPE §8.4 | v1 emits `ClaimAssessment` via API only; integration is a separate workstream (§4.5). |
| 4 | Regulatory requirements for automated decision support | SCOPE §8.5 | Compliance owner confirms per operating region; gates the `RoutingPolicy` sign-off (§6). |
| 5 | **Consistency eval set** (no labeled pairs) | §4.3 | Hand-label a seed set of matching/mismatching claim↔photo pairs; owner: data/eval. |
| 6 | **Duplicate corpus/index** cold-start | §4.4 | Seed from historical claim images; grow online; owner: data eng. |
| 7 | **Tamper labels / external model** availability | §4.5 | Research spike to pick a detector; keep advisory until validated; owner: ML research. |
| 8 | `RoutingPolicy` threshold values | §6, §8.2 | Placeholder defaults in config; **replace only after business/regulatory sign-off**. |

## 10. Errata (post-implementation)

- **§4.3 Cross-Modal Consistency Check — interim provider.** This section names
  `claude-opus-4-8` as the target VLM. The credential actually available during
  implementation was an OpenAI API key, so v1 ships
  `insurance_pipeline.claim.consistency_openai.OpenAIConsistencyClient` (structured
  outputs via `chat.completions.parse`, same citation-required agreement-flag
  contract, same prompt) behind the provider-agnostic
  `insurance_pipeline.claim.consistency.ConsistencyClient` protocol.
  `insurance_pipeline.claim.consistency_claude.ClaudeConsistencyClient` is a
  documented stub carrying the original `claude-opus-4-8` target — swapping the
  live provider is a one-line change in `claim/config.py`'s `_build_consistency`,
  never a change to the orchestrator, schema, or prompt contract. No other part
  of this document assumes a specific provider.

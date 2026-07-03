---
name: claim-architecture
description: Design the end-to-end system architecture for the Multimodal Insurance Claim Verification pipeline (car-damage claims). Maps SCOPE capabilities to components, chooses models/tools per capability, defines the data flow, decisioning/routing, explainability, and phasing on top of the existing UnifiedSample ingestion layer. Use when asked to design, plan, or propose the architecture / pipeline / system design for this car-damage insurance-claim application — i.e. everything downstream of data ingestion, which is already built.
---

# Claim Architecture Designer

Design the architecture for the **Multimodal Insurance Claim Verification** system: the
pipeline that consumes a claim's photos, structured form data, and supporting documents and
produces an explainable `approve / needs human review / reject` recommendation that a human
adjuster confirms. Ingestion is done — you build the design **on top of** it, you do not
redesign it.

## Ground truth to load first (do not skip)

Read these before proposing anything. The design must trace to them, not to generic ML lore.

1. `SCOPE.md` — the authoritative v1 boundary. Every component must serve an in-scope
   capability (§3.3) and nothing out of scope (§4). Note the hard constraints in §6:
   explainable, auditable, human-owns-final-decision, **fail-safe toward human review**.
2. `src/insurance_pipeline/ingestion/schema.py` — the `UnifiedSample` contract. This is the
   *input* to everything you design. The architecture must not require ingestion changes.
3. `.claude/skills/data-ingestion/SKILL.md` — task boundaries (severity vs detection vs
   parts live on **disjoint** images; never pool them) and what data is unlabeled.
4. `README.md` / `pyproject.toml` — stack conventions (installable package under
   `src/insurance_pipeline/`, stdlib-core + optional extras, pytest/mypy/ruff).
5. When the design leans on Claude / a VLM for any component, invoke the **claude-api** skill
   for current model IDs, pricing, and tool-use patterns — do not guess model names.

## Instructions

### Step 1: Frame the problem, confirm scope edges
Restate the job in one paragraph and list the **in-scope capabilities** you must deliver
(SCOPE §3.3) and the **exclusions** that constrain the design (§4 — no autonomous approval,
no payout valuation, no video/audio, English only). Surface any of SCOPE §8's open questions
that materially change the architecture; if one blocks a decision, ask the user rather than
guessing.

### Step 2: Map each capability to a component
For every SCOPE §3.3 capability, define one component. Use
`references/scope-to-components.md` as the starting map — it lists each capability, the
inputs it draws from `UnifiedSample`/claim payload, a recommended approach (specialized CV
model vs. VLM vs. deterministic check), and what training data (if any) already exists.
For each component specify: **inputs → outputs (typed) → approach → dependencies →
which SCOPE capability it satisfies**. Flag any capability with no supporting data as a
build-vs-buy / research risk.

### Step 3: Define the claim data contract
`UnifiedSample` is per-image and ingestion-facing. A *claim* is a bundle (N photos + one
claim form + optional documents). Define the `Claim` input record and the `ClaimAssessment`
output record (per-image findings, cross-modal consistency result, fraud/tamper signals,
severity band, recommendation, confidence, human-readable reasons, evidence links, audit id).
These two records are the spine of the system — everything reads/writes them.

### Step 4: Design the orchestration & data flow
Lay out the pipeline stages and how a claim flows through them: pre-checks → per-image
perception (detection/severity/tamper/dup) → cross-modal consistency → aggregation →
decision/routing → adjuster output + audit write. State what runs per-image vs per-claim,
what can run in parallel, and where results are cached/persisted. Prefer a modular stage
interface so components can be swapped or evaluated independently. Produce a diagram
(ASCII or mermaid).

### Step 5: Design the decision & human-in-the-loop layer
Define how component outputs combine into `approve / review / reject` + confidence. Keep it
**explainable** (transparent scoring/rules over an opaque blob) and **fail-safe**: low
confidence, missing evidence, or any hard fraud/tamper flag routes to human review. State the
routing thresholds as configurable policy, not hardcoded magic numbers, and note they need
business/regulatory sign-off (SCOPE §6, §8.2).

### Step 6: Cross-cutting concerns
Address, each briefly: **explainability & audit log** (every assessment traceable — SCOPE
§3.4), **data privacy/PII** handling of images and claim data, **fairness/bias** monitoring,
**evaluation** (how each component and the end-to-end recommendation are measured against the
precision/recall thresholds SCOPE §2 requires before rollout), and **failure/fallback**
behavior. Tie each back to the SCOPE §6 constraint it satisfies.

### Step 7: Phasing & MVP
Propose a build order: a thin end-to-end walking skeleton first (ingest → one perception
model → trivial rule → adjuster output + audit), then layer capabilities. Mark what is v1 vs.
deferred to SCOPE §7 future phases. Call out the riskiest component to de-risk early.

### Step 8: Write the design document
Produce `ARCHITECTURE.md` at the repo root using `references/architecture-template.md`.
Close with **open questions & risks** (feed unresolved SCOPE §8 items here). Keep it a
*design* — component contracts, data flow, and rationale — not implementation code. Offer to
scaffold the module/stage skeleton (under `src/insurance_pipeline/`) as a follow-up only if
the user asks.

## Guardrails
- **Never** design anything in SCOPE §4 (autonomous approval, payout valuation, video/audio,
  interior/structural damage, new intake portal). If tempted, it belongs in a §7 future-phase
  note, not v1.
- **Never** require changes to the ingestion layer or the `UnifiedSample` schema — consume it.
- **Never** pool severity, damage-type, and part labels as if one dataset — they are disjoint
  tasks on disjoint images (data-ingestion Step 5).
- The system **recommends**; a human decides. Any design that auto-finalizes a claim is wrong.
- Justify every model/tool choice against a SCOPE capability and the available data; when in
  doubt about a Claude/VLM choice, consult the **claude-api** skill instead of guessing.

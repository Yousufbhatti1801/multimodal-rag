
# Architecture — Multimodal Insurance Claim Verification (v1)

> Output template for the `claim-architecture` skill. Fill every section. Keep it a design
> document — contracts, data flow, rationale — not implementation code. Trace decisions to
> `SCOPE.md` sections.

## 1. Overview
One paragraph: what the system does, its single output (`approve / needs human review /
reject` + confidence + reasons for a human adjuster), and the guiding constraints
(explainable, auditable, human-owns-decision, fail-safe → human review).

## 2. Scope anchors
- **In-scope capabilities delivered** (SCOPE §3.3): bullet list, each → its component.
- **Explicit exclusions honored** (SCOPE §4): what this design deliberately does *not* do.
- **Assumptions & open questions** carried from SCOPE §5 / §8 that affect the design.

## 3. Data contracts
- **`Claim` (input):** the bundle — N photos, structured claim form fields, optional
  supporting documents, EXIF. Relationship to the ingestion `UnifiedSample` (per-image).
- **`ClaimAssessment` (output):** per-image findings, cross-modal consistency result,
  fraud/tamper signals, severity band, recommendation, confidence, human-readable reasons,
  evidence links, audit id.
Define both as typed records (fields + types + nullability). These are the system spine.

## 4. Components
One subsection per component (from `scope-to-components.md`). For each:
**purpose · SCOPE capability served · inputs → outputs (typed) · approach (model/tool + why) ·
data used · dependencies · known risks/unknowns.**

## 5. Orchestration & data flow
Pipeline stages and how a claim flows through them. What runs per-image vs. per-claim, what
parallelizes, where results persist/cache. Include a diagram (ASCII or mermaid). Show the
stage interface that lets components be swapped and evaluated independently.

## 6. Decision & human-in-the-loop layer
How component outputs combine into the recommendation + confidence. The routing policy
(thresholds as configurable policy, not magic numbers). The fail-safe rules: what forces
human review. Note where business/regulatory sign-off is required (SCOPE §6, §8.2).

## 7. Cross-cutting concerns
Explainability & audit log · data privacy/PII · fairness/bias monitoring · evaluation
strategy (per-component + end-to-end against SCOPE §2 thresholds) · failure/fallback
behavior. One short paragraph each, tied to the SCOPE §6 constraint it satisfies.

## 8. Phasing / MVP
Build order. The walking skeleton (thin end-to-end path) first, then layered capabilities.
v1 vs. deferred (SCOPE §7). The riskiest component and how it gets de-risked early.

## 9. Open questions & risks
Unresolved SCOPE §8 items, data gaps (capabilities with no labeled data), and design
decisions awaiting stakeholder input. Each with an owner or a proposed default.

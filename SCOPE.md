# Scope — Multimodal Insurance Claim Verification (v1)

**Document owner:** Project Management
**Status:** Draft for stakeholder review
**Last updated:** 2026-07-03

---

## 1. Purpose

The Multimodal Insurance Claim Verification system helps our claims team **verify insurance claims involving exterior damage** by analyzing multiple types of evidence together — photos, claim form data, and supporting documents — and producing a consistency assessment and recommendation for a human adjuster.

**v1 is deliberately narrow: it covers exterior damage only.** This document defines exactly what that means, what is included, and what is explicitly out of scope so we can ship a focused, high-quality first release.

---

## 2. Objectives (v1)

1. Reduce the time an adjuster spends manually reviewing exterior-damage claims.
2. Flag inconsistencies between the claimant's stated damage and the submitted photo evidence.
3. Detect duplicate, reused, or manipulated images.
4. Produce an explainable recommendation (approve / review / reject) that an adjuster confirms — **the human makes the final decision.**

### Success metrics
- ≥ X% of low-risk exterior claims auto-triaged for fast-track (target set with business team).
- Measurable reduction in average handling time per exterior claim.
- Fraud/inconsistency flag precision & recall meeting agreed thresholds before rollout.

---

## 3. In Scope

### 3.1 Damage type
- **Exterior damage only** — visible damage to the outer surface of the insured item.
  - Vehicle exterior: body panels, bumpers, doors, glass, lights, mirrors, dents, scratches, collision damage.
  - (If property line is included) Building exterior: walls, roof (visible/ground-level), windows, doors, fences, exterior structures.

### 3.2 Inputs the system will process (the "multimodal" part)
- **Images / photos** of the damage submitted by the claimant.
- **Structured claim data**: claim form fields (policy number, date/time of incident, location, description, claimed amount, item details).
- **Basic supporting documents**: police/incident report and repair estimate — used as text context for cross-checking (parsed as text, not deeply interpreted in v1).
- Image metadata (EXIF: timestamp, geolocation where available) for consistency checks.

### 3.3 Core capabilities
- **Cross-modal consistency check**: does the photo evidence match the written claim description, date, location, and damage type?
- **Damage detection & localization**: identify and describe visible exterior damage in the images.
- **Severity estimate**: rough severity band (minor / moderate / severe) to support triage — *not* a monetary payout figure.
- **Duplicate / reuse detection**: detect images reused across claims or lifted from known sources.
- **Basic manipulation / tampering signals**: flag likely edited or AI-generated images.
- **Recommendation output**: `approve` / `needs human review` / `reject` with a confidence score and human-readable reasons.
- **Adjuster review interface / API output**: results delivered to the adjuster with the evidence and reasoning attached.

### 3.4 Operational scope
- Batch and/or on-demand processing of submitted claims.
- Audit log of every automated assessment for compliance and traceability.
- English-language claim text and documents.

---

## 4. Out of Scope (v1)

These are explicitly **excluded** from the first release. Some are candidates for later phases (see Section 7).

### 4.1 Damage types
- ❌ **Interior damage** (vehicle cabin, engine/mechanical, building interiors, contents/belongings).
- ❌ **Non-visible / structural damage** requiring inspection or teardown (frame, electronics, water intrusion behind surfaces).
- ❌ **Total loss / write-off determination.**
- ❌ Damage types other than the exterior categories listed in 3.1.

### 4.2 Claim types & lines of business
- ❌ Injury, medical, liability, or bodily-harm claims.
- ❌ Theft, loss, or missing-item claims (no damage evidence to analyze).
- ❌ Health, life, travel, or liability insurance lines.
- ❌ Third-party / subrogation adjudication.

### 4.3 Decisions & actions
- ❌ **Autonomous approval or payout** — the system recommends; a human decides.
- ❌ **Monetary claim valuation / final settlement amount** (severity band only, not repair costing).
- ❌ Automated payment disbursement or policy actions.
- ❌ Legal determination of fault or liability.

### 4.4 Inputs & channels
- ❌ **Video** and live/streamed inspection footage.
- ❌ Real-time on-site / mobile-app capture guidance (assumes photos are already submitted).
- ❌ Non-English claims and documents.
- ❌ Audio inputs (recorded statements, call transcripts).
- ❌ Deep interpretation of complex legal/medical documents.

### 4.5 Systems & integrations
- ❌ Full production integration with core policy-admin / payment systems (v1 delivers assessment output; integration handled as a separate workstream unless prioritized).
- ❌ Building a new claimant-facing intake portal (assumes claims arrive via existing channels).

---

## 5. Assumptions

- Claimants submit reasonable-quality photos of the exterior damage.
- Existing intake channels provide claim data and images to the system.
- A human adjuster reviews and owns every final decision.
- Ground-truth / historical claim data is available to build and validate models.
- Legal, compliance, and data-privacy sign-off is obtained before processing real claimant data.

---

## 6. Constraints & Considerations

- **Regulatory / compliance**: automated assessments must be explainable and auditable; adverse recommendations require human review.
- **Data privacy**: claimant images and PII handled per applicable regulations.
- **Fairness**: models monitored to avoid bias across claimant segments.
- **Fallback**: any low-confidence or edge case routes to a human — the system fails safe toward human review.

---

## 7. Future Phases (not committed for v1)

- Interior and mechanical damage.
- Video and live inspection support.
- Automated repair-cost estimation.
- Additional insurance lines (property contents, etc.).
- Multi-language support.
- Deeper end-to-end integration with core claims/payment systems.

---

## 8. Open Questions (for stakeholder review)

1. Is v1 limited to **auto/vehicle exterior**, or does it also include **property exterior**?
2. What are the agreed accuracy/precision thresholds required before go-live?
3. What is the target auto-triage rate and handling-time reduction?
4. Which existing systems must the assessment output feed into for v1?
5. Confirmed regulatory requirements for automated decision support in our operating regions?

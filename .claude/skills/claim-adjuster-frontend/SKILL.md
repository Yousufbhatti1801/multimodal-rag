---
name: claim-adjuster-frontend
description: Build and extend the React frontend (adjuster console) for the Multimodal Insurance Claim Verification pipeline — a UI that submits claims to the FastAPI backend in src/insurance_pipeline/claim/api.py and renders explainable approve/review/reject assessments with evidence, reasons, precedents, and audit trail. Use when asked to build, scaffold, or modify the frontend/UI/web app/dashboard for this insurance claim project, or to add a React component/page that consumes its claim API.
---

# Claim Adjuster Frontend (React)

Builds the browser-facing "adjuster console" for this repo. There is **no frontend today** —
only the Python pipeline and its FastAPI surface (`src/insurance_pipeline/claim/api.py`). This
skill scaffolds one, from scratch or incrementally, as a separate `frontend/` app that talks to
that API over HTTP. It never touches Python pipeline logic — the API is the only integration
point (same delegation-only principle the backend itself follows in `api.py`/`cli.py`).

Read `references/api-contract.md` before writing any component — it is the authoritative shape
of every request/response the UI will send and render, taken directly from `schema.py`,
`policy.py`, and `api.py`. Do not invent fields; if a UI need isn't covered by the contract, flag
it rather than guessing a shape.

## Product framing (non-negotiable, from SCOPE.md §6 / CLAUDE.md)

- **The adjuster owns every final decision.** The UI presents a recommendation, not a verdict.
  Never render "Approved ✓" as a completed action — render it as "Recommended: approve" with an
  adjuster-facing accept/override control.
- **Explainable and auditable.** Every screen showing a recommendation must show the `reasons`
  list and `evidence_links` (image + bbox) that produced it, and link to `audit_id`. A
  recommendation with no visible reasons is a bug in the UI, not an acceptable simplification.
- **Fails safe toward review.** `review` is not a lesser state than approve/reject — style it
  neutrally, not as an error or warning. Missing/null fields (`severity_band: None`,
  `overall_consistent: None`) are meaningful signals, not "no data" — render them as "undetermined"
  rather than blank.

## Step 1: Confirm stack and scope

If this is the first frontend work in the repo, ask (don't assume) only what isn't already
decided:
- Confirm React + Vite + TypeScript (default recommendation below) unless the user already has
  a stack preference.
- Confirm which screens are in scope for this pass — don't build the full console when the user
  asked for one page. Candidate screens (see `references/api-contract.md` for the endpoints each
  needs):
  1. **Submit claim** — photo upload (multipart) + form fields → `POST /claims/assess/upload`
  2. **Assessment result** — recommendation, confidence, reasons, evidence overlays, per-image
     findings, consistency, precedents
  3. **Audit log** — `GET /audit`, `GET /audit/{audit_id}`
  4. **Policy inspector** — `GET /policy` (read-only, shows current thresholds/weights)
  5. **Precedent search/record** — `GET /precedents/search`, `POST /precedents`

## Step 2: Scaffold (new frontend only)

```bash
npm create vite@latest frontend -- --template react-ts
cd frontend && npm install
```

Suggested minimal deps — justify any addition beyond these, don't reach for a UI kit or state
library by default on a console this size:
- Routing: `react-router-dom` (only if >1 screen is in scope)
- Data fetching: plain `fetch` wrapped in `src/api/client.ts` (see reference) — no need for
  React Query unless polling/caching becomes an actual requirement
- No global state library — `useState`/`useReducer` per screen is enough for this surface area

Proxy API calls to the FastAPI dev server in `vite.config.ts`:
```ts
server: { proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: true, rewrite: p => p.replace(/^\/api/, '') } } }
```
so the app calls `/api/claims/assess/upload` in dev and a same-origin path in prod once both are
served together.

## Step 3: Type the API contract first

Before any component, write `frontend/src/api/types.ts` mirroring the dataclasses in
`references/api-contract.md` exactly (field names, optionality, union string literals for
`recommendation`). This is the single source of truth the rest of the UI imports from — do not
let individual components define their own ad-hoc shapes.

## Step 4: Build screens against the contract

- Bbox overlays: `Detection.bbox_xywh` and `EvidenceLink.bbox_xywh` are `[x, y, w, h]` in pixel
  space of the *original* image — draw with an absolutely-positioned SVG/div overlay scaled to
  the rendered `<img>` size (`naturalWidth`/`naturalHeight` ratio), not CSS `background-position`
  tricks.
- `recommendation` is exactly one of `"approve" | "review" | "reject"` — type it as a union, not
  `string`, so a typo in a new screen fails at compile time.
- Confidence (`0.0–1.0`) is distance-from-neutral per `policy.py` — display it as "confidence"
  next to the recommendation, never invert or re-derive it client-side.
- `stages` param (`AssessRequest.stages` / upload form's `stages`) is optional; when the UI lets
  an adjuster pick which stages to run, source valid values from `GET /stages` at runtime, not a
  hardcoded list — the backend's available stages depend on which optional deps/checkpoints are
  installed.

## Step 5: Verify

Run the backend (`pip install -e ".[dev,api]"` then `uvicorn insurance_pipeline.claim.api:app --reload`)
and the frontend dev server side by side, and drive one real submit-claim → view-assessment flow
in a browser before calling the work done — per this project's standing rule, don't claim a UI
feature works from types/tests alone.

## Reference

`references/api-contract.md` — full request/response shapes per endpoint, field-by-field, with
the nullability semantics that must survive into the UI.

# API contract (source: `src/insurance_pipeline/claim/api.py`, `schema.py`, `policy.py`)

Requires the backend's `api` extra: `pip install -e ".[dev,api]"`, run with
`uvicorn insurance_pipeline.claim.api:app --reload`. Interactive docs at `/docs` — cross-check
against this doc, but this doc calls out nullability/UI semantics `/docs` won't show.

All endpoints return plain JSON (dataclasses via `asdict`) — no envelope, no pagination wrapper.

## GET /health
`{"status": "ok"}` — liveness only.

## GET /stages
```json
{"stages": {"<stage_key>": {"kind": "per_image"|"per_claim"|"per_claim_context", "available": bool}}}
```
`available: false` means the stage's optional dependency/checkpoint isn't installed (e.g. no
trained detection model) — the UI should grey out or hide that stage as a selectable option, not
error when it's missing. Fetch this before rendering any "choose stages" control; don't hardcode
stage names beyond using them as map keys.

## POST /claims/assess/upload  (multipart/form-data — the browser-facing submit path)
Use this one for the "submit claim" screen; `POST /claims/assess` (JSON, local file paths) is for
server-side/batch callers only and won't work from a browser.

Request fields (all as multipart form fields except `photos`):
| field | type | required | notes |
|---|---|---|---|
| `claim_id` | string | yes | caller-assigned; UI can generate a UUID |
| `policy_number` | string | yes | |
| `incident_date` | string | yes | ISO-8601 date |
| `location` | string | yes | |
| `description` | string | yes | claimant's free-text account |
| `claimed_amount` | number | no | context only, never a valuation |
| `damage_type_claimed` | string | no | e.g. "dent" |
| `stages` | string | no | comma-separated stage keys, e.g. `"detection,severity,tamper"` |
| `policy` | string | no | server-side path to an alternate policy JSON; leave unset for default |
| `photos` | file[] | yes (≥1) | multiple files under the same field name |

Response: a `ClaimAssessment` (see below) — same shape whichever assess endpoint is called.

Missing/invalid photos are **not** rejected with a 4xx at this layer — they flow into the
pipeline's own pre-checks, which fail safe to `review`. Don't add client-side "must have valid
photo" blocking beyond "at least one file selected"; let the assessment surface the real reason.

Unknown stage names return **422** with `detail` listing valid stage names — surface that message
verbatim rather than a generic "bad request" toast.

## ClaimAssessment (the response body of both assess endpoints)

```ts
type Recommendation = "approve" | "review" | "reject";

interface ClaimAssessment {
  claim_id: string;
  audit_id: string;            // link to GET /audit/{audit_id}
  policy_version: string;      // e.g. "v0-placeholder" — render as "policy vX" near the recommendation
  per_image: ImageFinding[];
  consistency: ConsistencyResult;
  fraud_signals: string[];     // named signals, e.g. "duplicate_phash_hit"; empty array is meaningful (none fired), not "unknown"
  severity_band: "minor" | "moderate" | "severe" | null;  // claim-level roll-up; null = undetermined, not "no damage"
  recommendation: Recommendation;
  confidence: number;          // 0.0-1.0, distance from neutral midpoint — do not re-derive
  reasons: string[];           // ALWAYS render this list next to the recommendation, in order
  evidence_links: EvidenceLink[];
  precedents: PrecedentHit[];
}

interface ImageFinding {
  image_path: string;                    // absolute server-side path — see "image serving" note below
  detections: Detection[];
  severity_band: "minor" | "moderate" | "severe" | null;
  tamper_signals: string[];              // names only, e.g. "exif_software_editor" — not a verdict
  duplicate_hits: DuplicateHit[];
}

interface Detection {
  // from insurance_pipeline.ingestion.schema.Detection — check that module if fields below drift
  category: string;
  category_domain: "damage_type" | "part" | "damage";
  bbox_xywh: [number, number, number, number];  // pixel space of the original image
  confidence: number;
}

interface DuplicateHit {
  matched_claim_id: string | null;   // null = matched a known-source pool image, not another claim
  similarity: number;
  method: "phash" | "embedding";
}

interface ConsistencyResult {
  agreement_flags: Record<string, boolean | null>;  // null per-flag = that check was undecidable
  rationale: string;
  overall_consistent: boolean | null;  // null = fails safe to review; render as "undetermined", not blank
}

interface EvidenceLink {
  image_path: string;
  bbox_xywh: [number, number, number, number] | null;  // null = whole-image signal, no box to draw
  signal: string;   // matches an entry in fraud_signals/reasons — use to cross-link evidence to its reason
}

interface PrecedentHit {
  matched_claim_id: string;
  similarity: number;             // fused image+text similarity, 0.0-1.0
  final_decision: string;         // the past claim's human-decided outcome (free string, not the Recommendation union)
  rationale: string;
}
```

**Image serving**: `image_path` fields are server-side filesystem paths (temp dir for uploads,
cleaned up after the response is built), **not** URLs the browser can load. There is no
`GET /images/{path}` endpoint today. For the "submit claim" flow, keep the original `File` objects
client-side (e.g. in a `Map` keyed by filename) and render previews from those `File`s via
`URL.createObjectURL` — do not try to fetch `image_path` from the backend. Flag this gap to the
user if a screen needs to re-render evidence images for a *previously submitted* claim (e.g. from
the audit log) — that requires a new backend endpoint, out of scope for frontend-only work.

## GET /audit?n={n}
`{"records": AuditRecord[]}` — last `n` records (default 5), oldest-first within that slice.

## GET /audit/{audit_id}
A single `AuditRecord` (404 with `{"detail": ...}` if not found). Exact `AuditRecord` shape lives
in `audit.py` — read it before building this screen; it is not re-derived here because it isn't
exercised through `api.py`'s request/response models above.

## GET /policy?policy={path}
Returns `RoutingPolicy.to_dict()` — thresholds, `hard_signals`, `signal_weights`,
`conflict_weights`, `notes`. Read-only display screen: `notes` field literally says "Placeholder
thresholds — pending business/regulatory sign-off" — surface that string in the UI verbatim,
don't paraphrase it away, so adjusters don't mistake defaults for finalized business rules.

## GET /precedents/search?claim_id=&form_text=&image_paths=&k=
`image_paths` is a **comma-separated string** in the query string (flat query params), not a JSON
array. Response: `{"hits": PrecedentHit[]}`.

## POST /precedents
Body: `{claim_id, form_text, decision, damage_types?, severity_band?, image_paths?}`. This is
the **only** write path for human decisions feeding back into the system (SCOPE §4.9) — if the UI
adds an "adjuster confirms decision" control, wiring its submit action to this endpoint is the
correct integration point, not a new backend route.

## GET /duplicate-index/stats, POST /duplicate-index/entries
Admin/debug surface for the duplicate-detection store; not part of the adjuster's day-to-day flow
— lowest priority unless explicitly requested.

## Error shape
All errors are `{"detail": string}` with the relevant HTTP status (404, 422). There's a generic
`FileNotFoundError` handler returning 404 the same way. Render `detail` directly; don't build a
custom error-code mapping.

import { ApiError } from "./errors";
import type {
  AssessClaimUploadFields,
  ClaimAssessment,
  PrecedentRecordRequest,
  PrecedentRecordResponse,
  PrecedentSearchParams,
  PrecedentSearchResponse,
  StagesResponse,
} from "./types";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError(0, "network error");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      // `detail` is a string for every error this app's own endpoints raise
      // (see api-contract.md), but FastAPI's built-in request-validation 422s
      // (e.g. a missing required field) return a list of error objects instead —
      // stringify defensively so the UI never tries to render a non-string child.
      if (typeof body?.detail === "string") detail = body.detail;
      else if (body?.detail !== undefined) detail = JSON.stringify(body.detail);
    } catch {
      // no JSON body; fall back to statusText
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export function getStages(): Promise<StagesResponse> {
  return request<StagesResponse>("/stages");
}

export function assessClaimUpload(
  fields: AssessClaimUploadFields
): Promise<ClaimAssessment> {
  const form = new FormData();
  form.append("claim_id", fields.claim_id);
  form.append("policy_number", fields.policy_number);
  form.append("incident_date", fields.incident_date);
  form.append("location", fields.location);
  form.append("description", fields.description);
  if (fields.claimed_amount !== undefined) {
    form.append("claimed_amount", String(fields.claimed_amount));
  }
  if (fields.damage_type_claimed !== undefined) {
    form.append("damage_type_claimed", fields.damage_type_claimed);
  }
  if (fields.stages && fields.stages.length > 0) {
    form.append("stages", fields.stages.join(","));
  }
  for (const photo of fields.photos) {
    form.append("photos", photo, photo.name);
  }
  return request<ClaimAssessment>("/claims/assess/upload", {
    method: "POST",
    body: form,
  });
}

export function searchPrecedents(
  params: PrecedentSearchParams
): Promise<PrecedentSearchResponse> {
  const qs = new URLSearchParams();
  qs.set("claim_id", params.claim_id);
  qs.set("form_text", params.form_text);
  if (params.image_paths && params.image_paths.length > 0) {
    qs.set("image_paths", params.image_paths.join(","));
  }
  if (params.k !== undefined) {
    qs.set("k", String(params.k));
  }
  return request<PrecedentSearchResponse>(`/precedents/search?${qs.toString()}`);
}

export function recordPrecedent(
  body: PrecedentRecordRequest
): Promise<PrecedentRecordResponse> {
  return request<PrecedentRecordResponse>("/precedents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

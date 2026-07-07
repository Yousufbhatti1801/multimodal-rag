// Mirrors src/insurance_pipeline/claim/api.py + schema.py + ingestion/schema.py.
// Single source of truth — components import from here, never redeclare shapes.

export type Recommendation = "approve" | "review" | "reject";
export type SeverityBand = "minor" | "moderate" | "severe" | null;
export type StageKind = "per_image" | "per_claim" | "per_claim_context";

export interface StagesResponse {
  stages: Record<string, { kind: StageKind; available: boolean }>;
}

export interface Detection {
  category: string;
  category_domain: "damage_type" | "part" | "damage";
  bbox_xywh: [number, number, number, number];
  // Not present on the ingestion.schema.Detection dataclass as of writing —
  // verify against a live response before relying on it.
  confidence?: number;
}

export interface DuplicateHit {
  matched_claim_id: string | null;
  similarity: number;
  method: "phash" | "embedding";
}

export interface ImageFinding {
  image_path: string; // server-side temp path, not a browser URL
  detections: Detection[];
  severity_band: SeverityBand;
  tamper_signals: string[];
  duplicate_hits: DuplicateHit[];
}

export interface ConsistencyResult {
  agreement_flags: Record<string, boolean | null>;
  rationale: string;
  overall_consistent: boolean | null;
}

export interface EvidenceLink {
  image_path: string;
  bbox_xywh: [number, number, number, number] | null;
  signal: string;
}

export interface PrecedentHit {
  matched_claim_id: string;
  similarity: number;
  final_decision: string; // free historical string, not the Recommendation union
  rationale: string;
}

export interface ClaimAssessment {
  claim_id: string;
  audit_id: string;
  policy_version: string;
  per_image: ImageFinding[];
  consistency: ConsistencyResult;
  fraud_signals: string[];
  severity_band: SeverityBand;
  recommendation: Recommendation;
  confidence: number;
  reasons: string[];
  evidence_links: EvidenceLink[];
  precedents: PrecedentHit[];
}

export interface AssessClaimUploadFields {
  claim_id: string;
  policy_number: string;
  incident_date: string;
  location: string;
  description: string;
  claimed_amount?: number;
  damage_type_claimed?: string;
  stages?: string[];
  photos: File[];
}

export interface PrecedentSearchParams {
  claim_id: string;
  form_text: string;
  image_paths?: string[];
  k?: number;
}

export interface PrecedentSearchResponse {
  hits: PrecedentHit[];
}

export interface PrecedentRecordRequest {
  claim_id: string;
  form_text: string;
  decision: string;
  damage_types?: string[];
  severity_band?: string | null;
  image_paths?: string[];
}

export interface PrecedentRecordResponse {
  recorded: string;
  decision: string;
}

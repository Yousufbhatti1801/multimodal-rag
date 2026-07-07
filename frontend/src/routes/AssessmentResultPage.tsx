import { Navigate, useLocation } from "react-router-dom";
import { AuditLinkBadge } from "../components/assessment/AuditLinkBadge";
import { ConsistencyPanel } from "../components/assessment/ConsistencyPanel";
import { EvidenceGallery } from "../components/assessment/EvidenceGallery";
import { PerImageFindings } from "../components/assessment/PerImageFindings";
import { PrecedentsPanel } from "../components/assessment/PrecedentsPanel";
import { ReasonsList } from "../components/assessment/ReasonsList";
import { RecommendationBanner } from "../components/assessment/RecommendationBanner";
import { PrecedentRecordForm } from "../components/shared/PrecedentRecordForm";
import { Undetermined } from "../components/shared/Undetermined";
import type { ClaimAssessment } from "../api/types";

interface AssessmentResultState {
  assessment: ClaimAssessment;
  fileMap: Map<string, File>;
  formText?: string;
}

export function AssessmentResultPage() {
  const location = useLocation();
  const state = location.state as AssessmentResultState | null;

  if (!state?.assessment) {
    return (
      <div className="stack">
        <p className="muted">
          This assessment's evidence images are no longer available — resubmit the claim to
          view a fresh assessment.
        </p>
        <Navigate to="/" />
      </div>
    );
  }

  const { assessment, fileMap, formText } = state;

  return (
    <div className="stack">
      <div className="page-header">
        <h1>Assessment result</h1>
      </div>

      <RecommendationBanner
        recommendation={assessment.recommendation}
        confidence={assessment.confidence}
        policyVersion={assessment.policy_version}
      />

      <div className="card">
        <div className="kv-row">
          <span className="kv-label">Audit record</span>
          <AuditLinkBadge auditId={assessment.audit_id} />
        </div>
        <div className="kv-row">
          <span className="kv-label">Claim-level severity</span>
          <Undetermined value={assessment.severity_band}>{(v) => v}</Undetermined>
        </div>
      </div>

      <div className="card">
        <h3>Reasons</h3>
        <ReasonsList reasons={assessment.reasons} />
      </div>

      <div className="card">
        <ConsistencyPanel consistency={assessment.consistency} />
      </div>

      <div className="card">
        <h3>Per-image findings</h3>
        <PerImageFindings findings={assessment.per_image} fileMap={fileMap} />
      </div>

      <div className="card">
        <EvidenceGallery evidenceLinks={assessment.evidence_links} fileMap={fileMap} />
      </div>

      <div className="card">
        <h3>Precedents</h3>
        <PrecedentsPanel
          precedents={assessment.precedents}
          claimId={assessment.claim_id}
          formText={formText ?? ""}
        />
      </div>

      <div className="card">
        <h3>Adjuster decision</h3>
        <PrecedentRecordForm
          claimId={assessment.claim_id}
          formText={formText ?? ""}
          decision={assessment.recommendation}
          severityBand={assessment.severity_band}
        />
      </div>
    </div>
  );
}

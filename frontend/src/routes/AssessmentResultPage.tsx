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
      <div>
        <p>
          This assessment's evidence images are no longer available — resubmit the claim to
          view a fresh assessment.
        </p>
        <Navigate to="/" />
      </div>
    );
  }

  const { assessment, fileMap, formText } = state;

  return (
    <div style={{ display: "grid", gap: 20, maxWidth: 800 }}>
      <RecommendationBanner
        recommendation={assessment.recommendation}
        confidence={assessment.confidence}
        policyVersion={assessment.policy_version}
      />
      <AuditLinkBadge auditId={assessment.audit_id} />
      <p>
        Claim-level severity:{" "}
        <Undetermined value={assessment.severity_band}>{(v) => v}</Undetermined>
      </p>
      <ReasonsList reasons={assessment.reasons} />
      <ConsistencyPanel consistency={assessment.consistency} />
      <PerImageFindings findings={assessment.per_image} fileMap={fileMap} />
      <EvidenceGallery evidenceLinks={assessment.evidence_links} fileMap={fileMap} />
      <PrecedentsPanel
        precedents={assessment.precedents}
        claimId={assessment.claim_id}
        formText={formText ?? ""}
      />
      <div>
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

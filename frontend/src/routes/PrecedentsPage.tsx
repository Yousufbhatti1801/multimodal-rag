import { useLocation } from "react-router-dom";
import { PrecedentRecordForm } from "../components/shared/PrecedentRecordForm";
import { PrecedentSearchForm } from "../components/precedents/PrecedentSearchForm";

interface PrecedentsPrefillState {
  claim_id?: string;
  form_text?: string;
}

export function PrecedentsPage() {
  const location = useLocation();
  const prefill = (location.state as PrecedentsPrefillState | null) ?? {};

  return (
    <div className="stack">
      <div className="page-header">
        <h1>Precedents</h1>
        <p>Search adjudicated claims by photo and form text, or record a new decision.</p>
      </div>
      <div className="card">
        <h3>Search precedents</h3>
        <PrecedentSearchForm
          initialClaimId={prefill.claim_id}
          initialFormText={prefill.form_text}
        />
      </div>
      <div className="card">
        <h3>Record a decision</h3>
        <PrecedentRecordForm
          claimId={prefill.claim_id ?? ""}
          formText={prefill.form_text ?? ""}
          editableClaimContext
        />
      </div>
    </div>
  );
}

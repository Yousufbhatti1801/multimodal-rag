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
    <div style={{ display: "grid", gap: 32 }}>
      <div>
        <h1>Search precedents</h1>
        <PrecedentSearchForm
          initialClaimId={prefill.claim_id}
          initialFormText={prefill.form_text}
        />
      </div>
      <div>
        <h2>Record a decision</h2>
        <PrecedentRecordForm
          claimId={prefill.claim_id ?? ""}
          formText={prefill.form_text ?? ""}
          editableClaimContext
        />
      </div>
    </div>
  );
}

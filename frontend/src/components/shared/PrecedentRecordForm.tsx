import { useState } from "react";
import { recordPrecedent } from "../../api/client";
import { ApiError } from "../../api/errors";
import { ErrorBanner } from "./ErrorBanner";

interface PrecedentRecordFormProps {
  claimId: string;
  formText: string;
  decision?: string; // prefill, e.g. the pipeline's recommendation
  severityBand?: string | null;
  // Assessment screen passes fixed claim context (read-only display);
  // the standalone Precedents screen has no fixed claim in context, so it
  // renders these as editable inputs instead.
  editableClaimContext?: boolean;
}

export function PrecedentRecordForm({
  claimId: initialClaimId,
  formText: initialFormText,
  decision: initialDecision = "",
  severityBand: initialSeverityBand = "",
  editableClaimContext = false,
}: PrecedentRecordFormProps) {
  const [claimId, setClaimId] = useState(initialClaimId);
  const [formText, setFormText] = useState(initialFormText);
  const [decision, setDecision] = useState(initialDecision);
  const [damageTypes, setDamageTypes] = useState("");
  const [severityBand, setSeverityBand] = useState(initialSeverityBand ?? "");
  const [imagePaths, setImagePaths] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recorded, setRecorded] = useState<string | null>(null);

  const canSubmit = decision.trim() !== "" && claimId.trim() !== "" && formText.trim() !== "";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await recordPrecedent({
        claim_id: claimId,
        form_text: formText,
        decision,
        damage_types: damageTypes
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        severity_band: severityBand || null,
        image_paths: imagePaths
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setRecorded(res.decision);
    } catch (e) {
      setError(e instanceof ApiError ? e.detail : String(e));
    } finally {
      setSubmitting(false);
    }
  }

  if (recorded) {
    return <p>Decision recorded: {recorded}</p>;
  }

  return (
    <form onSubmit={handleSubmit} style={{ display: "grid", gap: 8, maxWidth: 400 }}>
      {editableClaimContext ? (
        <>
          <label>
            Claim ID
            <input value={claimId} onChange={(e) => setClaimId(e.target.value)} required />
          </label>
          <label>
            Form text
            <textarea value={formText} onChange={(e) => setFormText(e.target.value)} required />
          </label>
        </>
      ) : (
        <p style={{ color: "#6b7280" }}>
          Recording for claim {claimId}
        </p>
      )}
      <label>
        Decision
        <input value={decision} onChange={(e) => setDecision(e.target.value)} required />
      </label>
      <label>
        Damage types (comma-separated)
        <input value={damageTypes} onChange={(e) => setDamageTypes(e.target.value)} />
      </label>
      <label>
        Severity band
        <select value={severityBand} onChange={(e) => setSeverityBand(e.target.value)}>
          <option value="">unset</option>
          <option value="minor">minor</option>
          <option value="moderate">moderate</option>
          <option value="severe">severe</option>
        </select>
      </label>
      <label>
        Image paths (comma-separated, optional)
        <input value={imagePaths} onChange={(e) => setImagePaths(e.target.value)} />
      </label>
      <ErrorBanner detail={error} />
      <button type="submit" disabled={submitting || !canSubmit}>
        {submitting ? "Recording…" : "Record decision"}
      </button>
    </form>
  );
}

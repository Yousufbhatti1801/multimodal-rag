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
    return <p>Decision recorded: <strong>{recorded}</strong></p>;
  }

  return (
    <form onSubmit={handleSubmit} className="form-grid">
      {editableClaimContext ? (
        <>
          <label className="field">
            Claim ID
            <input className="input" value={claimId} onChange={(e) => setClaimId(e.target.value)} required />
          </label>
          <label className="field">
            Form text
            <textarea
              className="textarea"
              value={formText}
              onChange={(e) => setFormText(e.target.value)}
              required
            />
          </label>
        </>
      ) : (
        <p className="muted">Recording for claim {claimId}</p>
      )}
      <label className="field">
        Decision
        <input className="input" value={decision} onChange={(e) => setDecision(e.target.value)} required />
      </label>
      <label className="field">
        Damage types <span className="field-hint">(comma-separated)</span>
        <input className="input" value={damageTypes} onChange={(e) => setDamageTypes(e.target.value)} />
      </label>
      <label className="field">
        Severity band
        <select className="select" value={severityBand} onChange={(e) => setSeverityBand(e.target.value)}>
          <option value="">unset</option>
          <option value="minor">minor</option>
          <option value="moderate">moderate</option>
          <option value="severe">severe</option>
        </select>
      </label>
      <label className="field">
        Image paths <span className="field-hint">(comma-separated, optional)</span>
        <input className="input" value={imagePaths} onChange={(e) => setImagePaths(e.target.value)} />
      </label>
      <ErrorBanner detail={error} />
      <button type="submit" className="btn btn-primary" disabled={submitting || !canSubmit}>
        {submitting ? "Recording…" : "Record decision"}
      </button>
    </form>
  );
}

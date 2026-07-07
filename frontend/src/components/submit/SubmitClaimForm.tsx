import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { assessClaimUpload } from "../../api/client";
import { ApiError } from "../../api/errors";
import { buildFilenameMap } from "../../lib/filenameMap";
import { ErrorBanner } from "../shared/ErrorBanner";
import {
  ClaimFormFields,
  emptyClaimFormValues,
  isClaimFormValid,
  type ClaimFormValues,
} from "./ClaimFormFields";
import { PhotoDropzone } from "./PhotoDropzone";
import { StagePicker } from "./StagePicker";

export function SubmitClaimForm() {
  const navigate = useNavigate();
  const [values, setValues] = useState<ClaimFormValues>(emptyClaimFormValues);
  const [files, setFiles] = useState<File[]>([]);
  const [stages, setStages] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = isClaimFormValid(values) && files.length >= 1 && !submitting;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    setError(null);
    try {
      const assessment = await assessClaimUpload({
        claim_id: values.claim_id,
        policy_number: values.policy_number,
        incident_date: values.incident_date,
        location: values.location,
        description: values.description,
        claimed_amount: values.claimed_amount ? Number(values.claimed_amount) : undefined,
        damage_type_claimed: values.damage_type_claimed || undefined,
        stages: stages.length > 0 ? stages : undefined,
        photos: files,
      });
      const fileMap = buildFilenameMap(files);
      navigate("/assessment", { state: { assessment, fileMap, formText: values.description } });
    } catch (e) {
      setError(e instanceof ApiError ? e.detail : String(e));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="stack">
      <div className="card">
        <ClaimFormFields values={values} onChange={setValues} />
      </div>
      <div className="card">
        <h3>Photos</h3>
        <PhotoDropzone files={files} onChange={setFiles} />
      </div>
      <div className="card">
        <StagePicker selected={stages} onChange={setStages} />
      </div>
      <ErrorBanner detail={error} />
      <button type="submit" className="btn btn-primary btn-block" disabled={!canSubmit}>
        {submitting ? "Submitting…" : "Submit claim"}
      </button>
    </form>
  );
}

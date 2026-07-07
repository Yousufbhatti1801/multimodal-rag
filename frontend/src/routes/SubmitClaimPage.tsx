import { SubmitClaimForm } from "../components/submit/SubmitClaimForm";

export function SubmitClaimPage() {
  return (
    <div>
      <div className="page-header">
        <h1>Submit claim</h1>
        <p>Upload photos and claim details to generate an explainable review recommendation.</p>
      </div>
      <SubmitClaimForm />
    </div>
  );
}

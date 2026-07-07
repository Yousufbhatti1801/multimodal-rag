import { Link } from "react-router-dom";
import type { PrecedentHit } from "../../api/types";

interface PrecedentsPanelProps {
  precedents: PrecedentHit[];
  claimId: string;
  formText: string;
}

export function PrecedentsPanel({ precedents, claimId, formText }: PrecedentsPanelProps) {
  return (
    <div>
      <h3>Precedents</h3>
      {precedents.length === 0 ? (
        <p style={{ color: "#6b7280" }}>No precedents matched.</p>
      ) : (
        <ul>
          {precedents.map((p, i) => (
            <li key={i}>
              claim {p.matched_claim_id} — similarity {p.similarity.toFixed(2)} — decision:{" "}
              <em>{p.final_decision}</em>
              <div style={{ color: "#6b7280" }}>{p.rationale}</div>
            </li>
          ))}
        </ul>
      )}
      <Link to="/precedents" state={{ claim_id: claimId, form_text: formText }}>
        Search more precedents
      </Link>
    </div>
  );
}

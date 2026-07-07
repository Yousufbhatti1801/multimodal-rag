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
      {precedents.length === 0 ? (
        <p className="muted">No precedents matched.</p>
      ) : (
        <ul className="plain-list">
          {precedents.map((p, i) => (
            <li key={i} className="precedent-item">
              <div className="precedent-item-head">
                <span>
                  claim {p.matched_claim_id} — similarity {p.similarity.toFixed(2)}
                </span>
                <em>{p.final_decision}</em>
              </div>
              <div className="muted">{p.rationale}</div>
            </li>
          ))}
        </ul>
      )}
      <p style={{ marginTop: 12 }}>
        <Link to="/precedents" state={{ claim_id: claimId, form_text: formText }}>
          Search more precedents →
        </Link>
      </p>
    </div>
  );
}

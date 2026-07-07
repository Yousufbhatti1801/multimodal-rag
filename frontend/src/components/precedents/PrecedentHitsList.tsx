import type { PrecedentHit } from "../../api/types";

interface PrecedentHitsListProps {
  hits: PrecedentHit[];
}

export function PrecedentHitsList({ hits }: PrecedentHitsListProps) {
  if (hits.length === 0) return <p className="muted">No precedents matched.</p>;

  return (
    <ul className="plain-list" style={{ marginTop: 16 }}>
      {hits.map((hit, i) => (
        <li key={i} className="precedent-item">
          <div className="precedent-item-head">
            <span>
              claim {hit.matched_claim_id} — similarity {hit.similarity.toFixed(2)}
            </span>
            <em>{hit.final_decision}</em>
          </div>
          <div className="muted">{hit.rationale}</div>
        </li>
      ))}
    </ul>
  );
}

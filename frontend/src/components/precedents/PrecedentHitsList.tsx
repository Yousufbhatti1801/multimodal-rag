import type { PrecedentHit } from "../../api/types";

interface PrecedentHitsListProps {
  hits: PrecedentHit[];
}

export function PrecedentHitsList({ hits }: PrecedentHitsListProps) {
  if (hits.length === 0) return <p style={{ color: "#6b7280" }}>No precedents matched.</p>;

  return (
    <ul>
      {hits.map((hit, i) => (
        <li key={i}>
          claim {hit.matched_claim_id} — similarity {hit.similarity.toFixed(2)} — decision:{" "}
          <em>{hit.final_decision}</em>
          <div style={{ color: "#6b7280" }}>{hit.rationale}</div>
        </li>
      ))}
    </ul>
  );
}

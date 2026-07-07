import { Undetermined } from "../shared/Undetermined";
import type { ConsistencyResult } from "../../api/types";

interface ConsistencyPanelProps {
  consistency: ConsistencyResult;
}

export function ConsistencyPanel({ consistency }: ConsistencyPanelProps) {
  return (
    <div>
      <h3>Consistency</h3>
      <p>
        Overall consistent:{" "}
        <Undetermined value={consistency.overall_consistent}>
          {(v) => (v ? "yes" : "no")}
        </Undetermined>
      </p>
      <ul>
        {Object.entries(consistency.agreement_flags).map(([flag, value]) => (
          <li key={flag}>
            {flag}:{" "}
            <Undetermined value={value}>{(v) => (v ? "yes" : "no")}</Undetermined>
          </li>
        ))}
      </ul>
      <p style={{ color: "#6b7280" }}>{consistency.rationale}</p>
    </div>
  );
}

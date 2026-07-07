import { Undetermined } from "../shared/Undetermined";
import type { ConsistencyResult } from "../../api/types";

interface ConsistencyPanelProps {
  consistency: ConsistencyResult;
}

export function ConsistencyPanel({ consistency }: ConsistencyPanelProps) {
  return (
    <div>
      <h3>Consistency</h3>
      <div className="stack-sm">
        <div className="kv-row">
          <span className="kv-label">Overall consistent</span>
          <Undetermined value={consistency.overall_consistent}>
            {(v) => (v ? "yes" : "no")}
          </Undetermined>
        </div>
        {Object.entries(consistency.agreement_flags).map(([flag, value]) => (
          <div className="kv-row" key={flag}>
            <span className="kv-label">{flag}</span>
            <Undetermined value={value}>{(v) => (v ? "yes" : "no")}</Undetermined>
          </div>
        ))}
      </div>
      {consistency.rationale && <p className="muted" style={{ marginTop: 12 }}>{consistency.rationale}</p>}
    </div>
  );
}

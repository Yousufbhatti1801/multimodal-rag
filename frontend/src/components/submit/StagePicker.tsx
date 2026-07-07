import { useEffect, useState } from "react";
import { getStages } from "../../api/client";
import type { StagesResponse } from "../../api/types";

interface StagePickerProps {
  selected: string[];
  onChange: (selected: string[]) => void;
}

export function StagePicker({ selected, onChange }: StagePickerProps) {
  const [stages, setStages] = useState<StagesResponse["stages"] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    getStages()
      .then((res) => setStages(res.stages))
      .catch(() => setFailed(true));
  }, []);

  // Fetch failing (or still loading) is not blocking: `stages` stays unset
  // on the request, which means "run everything" server-side.
  if (failed || !stages) return null;

  function toggle(key: string) {
    if (selected.includes(key)) {
      onChange(selected.filter((s) => s !== key));
    } else {
      onChange([...selected, key]);
    }
  }

  return (
    <fieldset className="field-group">
      <legend>Stages (leave all unchecked to run every available stage)</legend>
      {Object.entries(stages).map(([key, spec]) => (
        <label
          key={key}
          title={spec.available ? undefined : "unavailable — dependency/checkpoint not installed"}
          className="checkbox-row"
          style={{ opacity: spec.available ? 1 : 0.5 }}
        >
          <input
            type="checkbox"
            disabled={!spec.available}
            checked={selected.includes(key)}
            onChange={() => toggle(key)}
          />
          {key} <span className="muted">({spec.kind})</span>
          {!spec.available && <span className="muted"> — unavailable</span>}
        </label>
      ))}
    </fieldset>
  );
}

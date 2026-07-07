import { BBoxOverlay } from "../shared/BBoxOverlay";
import { Undetermined } from "../shared/Undetermined";
import { useObjectUrls } from "../../hooks/useObjectUrls";
import { resolveFileForImagePath } from "../../lib/filenameMap";
import type { ImageFinding } from "../../api/types";

interface PerImageFindingsProps {
  findings: ImageFinding[];
  fileMap: Map<string, File>;
}

export function PerImageFindings({ findings, fileMap }: PerImageFindingsProps) {
  const { urlFor } = useObjectUrls();

  return (
    <div>
      <h3>Per-image findings</h3>
      {findings.map((finding, i) => {
        const file = resolveFileForImagePath(fileMap, finding.image_path);
        return (
          <div key={i} style={{ border: "1px solid #374151", borderRadius: 8, padding: 12, marginBottom: 12 }}>
            {file ? (
              <BBoxOverlay
                src={urlFor(file)}
                alt={finding.image_path}
                boxes={finding.detections.map((d) => ({
                  bbox_xywh: d.bbox_xywh,
                  label: `${d.category} (${d.category_domain})`,
                }))}
              />
            ) : (
              <div style={{ color: "#6b7280" }}>image not available</div>
            )}
            <p>
              Severity:{" "}
              <Undetermined value={finding.severity_band}>{(v) => v}</Undetermined>
            </p>
            <p>
              Tamper signals (signals, not a verdict):{" "}
              {finding.tamper_signals.length > 0 ? finding.tamper_signals.join(", ") : "none"}
            </p>
            {finding.duplicate_hits.length > 0 && (
              <table>
                <thead>
                  <tr>
                    <th>Matched claim</th>
                    <th>Similarity</th>
                    <th>Method</th>
                  </tr>
                </thead>
                <tbody>
                  {finding.duplicate_hits.map((hit, j) => (
                    <tr key={j}>
                      <td>{hit.matched_claim_id ?? "known-source pool image"}</td>
                      <td>{hit.similarity.toFixed(2)}</td>
                      <td>{hit.method}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        );
      })}
    </div>
  );
}

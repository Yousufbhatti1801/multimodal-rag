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
    <div className="finding-grid">
      {findings.map((finding, i) => {
        const file = resolveFileForImagePath(fileMap, finding.image_path);
        return (
          <div key={i} className="finding-card">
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
              <div className="image-missing">image not available</div>
            )}
            <div className="kv-row">
              <span className="kv-label">Severity</span>
              <Undetermined value={finding.severity_band}>{(v) => v}</Undetermined>
            </div>
            <div className="kv-row">
              <span className="kv-label">Tamper signals (signals, not a verdict)</span>
              <span>{finding.tamper_signals.length > 0 ? finding.tamper_signals.join(", ") : "none"}</span>
            </div>
            {finding.duplicate_hits.length > 0 && (
              <table className="data-table">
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

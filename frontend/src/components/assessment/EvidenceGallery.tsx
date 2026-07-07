import { BBoxOverlay } from "../shared/BBoxOverlay";
import { useObjectUrls } from "../../hooks/useObjectUrls";
import { resolveFileForImagePath } from "../../lib/filenameMap";
import type { EvidenceLink } from "../../api/types";

interface EvidenceGalleryProps {
  evidenceLinks: EvidenceLink[];
  fileMap: Map<string, File>;
}

export function EvidenceGallery({ evidenceLinks, fileMap }: EvidenceGalleryProps) {
  const { urlFor } = useObjectUrls();

  if (evidenceLinks.length === 0) return null;

  return (
    <div>
      <h3>Evidence</h3>
      <div className="evidence-grid">
        {evidenceLinks.map((link, i) => {
          const file = resolveFileForImagePath(fileMap, link.image_path);
          return (
            <div key={i} id={`evidence-${link.signal}`} className="evidence-item">
              {file ? (
                <BBoxOverlay
                  src={urlFor(file)}
                  alt={link.signal}
                  boxes={link.bbox_xywh ? [{ bbox_xywh: link.bbox_xywh, label: link.signal }] : []}
                />
              ) : (
                <div className="image-missing">image not available</div>
              )}
              <p className="evidence-caption">{link.signal}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

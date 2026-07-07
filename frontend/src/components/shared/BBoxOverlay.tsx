import { useEffect, useRef, useState } from "react";
import { scaleBBox } from "../../lib/bbox";

export interface BBoxItem {
  bbox_xywh: [number, number, number, number];
  label?: string;
  color?: string;
}

interface BBoxOverlayProps {
  src: string;
  alt: string;
  boxes: BBoxItem[];
}

export function BBoxOverlay({ src, alt, boxes }: BBoxOverlayProps) {
  const imgRef = useRef<HTMLImageElement | null>(null);
  const [natural, setNatural] = useState<{ w: number; h: number } | null>(null);
  const [rendered, setRendered] = useState<{ w: number; h: number } | null>(null);

  function onLoad(e: React.SyntheticEvent<HTMLImageElement>) {
    const img = e.currentTarget;
    setNatural({ w: img.naturalWidth, h: img.naturalHeight });
    setRendered({ w: img.clientWidth, h: img.clientHeight });
  }

  useEffect(() => {
    const img = imgRef.current;
    if (!img) return;
    const observer = new ResizeObserver(() => {
      setRendered({ w: img.clientWidth, h: img.clientHeight });
    });
    observer.observe(img);
    return () => observer.disconnect();
  }, []);

  return (
    <div style={{ position: "relative", display: "inline-block", maxWidth: "100%" }}>
      <img
        ref={imgRef}
        src={src}
        alt={alt}
        onLoad={onLoad}
        style={{
          display: "block",
          maxWidth: "100%",
          height: "auto",
          borderRadius: "var(--radius-sm)",
          border: "1px solid var(--border)",
        }}
      />
      {natural &&
        rendered &&
        boxes.map((box, i) => {
          const scaled = scaleBBox(box.bbox_xywh, natural.w, natural.h, rendered.w, rendered.h);
          return (
            <div
              key={i}
              title={box.label}
              style={{
                position: "absolute",
                left: scaled.left,
                top: scaled.top,
                width: scaled.width,
                height: scaled.height,
                border: `2px solid ${box.color ?? "#e11d48"}`,
                boxSizing: "border-box",
                pointerEvents: "none",
                borderRadius: 3,
              }}
            >
              {box.label && (
                <span
                  style={{
                    position: "absolute",
                    top: -20,
                    left: 0,
                    fontSize: 11,
                    background: box.color ?? "#e11d48",
                    color: "#fff",
                    padding: "1px 5px",
                    borderRadius: 3,
                    whiteSpace: "nowrap",
                  }}
                >
                  {box.label}
                </span>
              )}
            </div>
          );
        })}
    </div>
  );
}

export interface RenderedBox {
  left: number;
  top: number;
  width: number;
  height: number;
}

/**
 * Scales a bbox_xywh (pixel space of the original image) into CSS pixels
 * for an absolutely-positioned overlay div matching the rendered <img> size.
 */
export function scaleBBox(
  bboxXywh: [number, number, number, number],
  naturalWidth: number,
  naturalHeight: number,
  renderedWidth: number,
  renderedHeight: number
): RenderedBox {
  const scaleX = naturalWidth > 0 ? renderedWidth / naturalWidth : 0;
  const scaleY = naturalHeight > 0 ? renderedHeight / naturalHeight : 0;
  const [x, y, w, h] = bboxXywh;
  return {
    left: x * scaleX,
    top: y * scaleY,
    width: w * scaleX,
    height: h * scaleY,
  };
}

import { CircleAlert } from "lucide-react";
import type { Box } from "../types";

/**
 * The student's photo with a red circle drawn around the first wrong line.
 * Boxes come from the backend in 0..1000 units of the image's width and height,
 * so an SVG with the same viewBox lines up at any display size.
 */
export function PhotoMarker({ src, box, label }: { src: string; box: Box | null; label: string }) {
  const ring = box ? ellipseFor(box) : null;
  return (
    <figure className="photo">
      <img src={src} alt="Your handwritten working" />
      {ring && (
        <svg className="photo-overlay" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden>
          <ellipse className="ring-halo" cx={ring.cx} cy={ring.cy} rx={ring.rx} ry={ring.ry} />
          <ellipse className="ring" cx={ring.cx} cy={ring.cy} rx={ring.rx} ry={ring.ry} pathLength={1} />
        </svg>
      )}
      {ring && (() => {
        // beside the ring (right if there's room, else left), so it never covers the next line
        const right = (ring.cx + ring.rx) / 10, left = (ring.cx - ring.rx) / 10;
        const side = right < 72 ? { left: `${right}%`, transform: "translate(8px, -50%)" }
          : { left: `${left}%`, transform: "translate(calc(-100% - 8px), -50%)" };
        return <figcaption className="photo-tag" style={{ ...side, top: `${ring.cy / 10}%` }}>
          <CircleAlert size={13} strokeWidth={2.4} aria-hidden />{label}
        </figcaption>;
      })()}
    </figure>
  );
}

function ellipseFor([x0, y0, x1, y1]: Box) {
  // a little room around the writing, so the ring circles it instead of cutting through it
  const w = x1 - x0, h = y1 - y0;
  return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, rx: w / 2 + Math.max(18, w * 0.06), ry: h / 2 + Math.max(22, h * 0.45) };
}

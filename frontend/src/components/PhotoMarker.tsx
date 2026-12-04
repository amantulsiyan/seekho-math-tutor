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
        // never over the next line: beside an upright ring (right if there's room, else left);
        // at the end of a tall one (a sideways photo), where the lines on either side don't reach
        const right = (ring.cx + ring.rx) / 10, left = (ring.cx - ring.rx) / 10;
        const bottom = (ring.cy + ring.ry) / 10, top = (ring.cy - ring.ry) / 10;
        const side = ring.tall
          ? bottom < 92 ? { left: `${ring.cx / 10}%`, top: `${bottom}%`, transform: "translate(-50%, 6px)" }
            : { left: `${ring.cx / 10}%`, top: `${top}%`, transform: "translate(-50%, calc(-100% - 6px))" }
          : right < 72 ? { left: `${right}%`, top: `${ring.cy / 10}%`, transform: "translate(8px, -50%)" }
            : { left: `${left}%`, top: `${ring.cy / 10}%`, transform: "translate(calc(-100% - 8px), -50%)" };
        return <figcaption className="photo-tag" style={side}>
          <CircleAlert size={13} strokeWidth={2.4} aria-hidden />{label}
        </figcaption>;
      })()}
    </figure>
  );
}

function ellipseFor([x0, y0, x1, y1]: Box) {
  // a little room along the line and more across it, so the ring circles the writing instead of
  // cutting through it. A tall box is a line in a sideways photo: the same, turned.
  const w = x1 - x0, h = y1 - y0;
  const along = (n: number) => n / 2 + Math.max(18, n * 0.06);
  if (h > w) {
    // a line in a sideways photo: its neighbours sit close on either side, so keep the ring slim across it
    return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, rx: w / 2 + Math.max(14, w * 0.1), ry: along(h), tall: true };
  }
  return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, rx: along(w), ry: h / 2 + Math.max(22, h * 0.45), tall: false };
}

/** Small building blocks shared by every screen. */
import { useCallback, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type KeyboardEvent, type ReactNode } from "react";
import { AlertCircle, AlertTriangle, Check, Loader2 } from "lucide-react";
import type { LucideIcon } from "lucide-react";

type Variant = "primary" | "secondary" | "plain";

export function Button({ variant = "primary", icon: Icon, size, children, className = "", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; icon?: LucideIcon; size?: "sm" | "lg" }) {
  return (
    <button type="button" className={`btn btn-${variant}${size ? ` btn-${size}` : ""} ${className}`} {...rest}>
      {Icon && <Icon size={size === "sm" ? 15 : 17} strokeWidth={2} aria-hidden />}
      {children && <span>{children}</span>}
    </button>
  );
}

export function IconButton({ icon: Icon, label, className = "icon-btn", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button type="button" className={className} aria-label={label} title={label} {...rest}>
      <Icon size={17} strokeWidth={2} aria-hidden />
    </button>
  );
}

/** A surface with an optional header: icon tile, title, and something on the right. */
export function Card({ title, icon: Icon, aside, children, className = "" }:
  { title?: string; icon?: LucideIcon; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {title && (
        <header className="card-head">
          {Icon && <span className="card-icon"><Icon size={16} strokeWidth={2} aria-hidden /></span>}
          <h2>{title}</h2>
          {aside && <div className="card-aside">{aside}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export type StatusKind = "busy" | "error" | "warn";

export function Status({ kind, text }: { kind: StatusKind | null; text: string }) {
  if (!text || !kind) return <div className="status-slot" aria-live="polite" />;
  const Icon = kind === "busy" ? Loader2 : kind === "error" ? AlertCircle : AlertTriangle;
  return (
    <div className={`status status-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon size={16} aria-hidden className={kind === "busy" ? "spin" : undefined} />
      <span>{text}</span>
    </div>
  );
}

/**
 * A row of mutually exclusive options with a thumb that slides to the chosen one.
 * Pattern from 21st.dev (Halaska UI's SegmentedControl): a radiogroup, arrow keys
 * move and select, the thumb is measured from the chosen button. Each option can
 * carry a short label for narrow screens.
 */
export function SegmentedControl<T extends string>({ options, value, onChange, label }: {
  options: { value: T; label: string; short?: string }[];
  value: T;
  onChange: (v: T) => void;
  label: string;
}) {
  const root = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState<{ left: number; width: number } | null>(null);

  const measure = useCallback(() => {
    const btn = root.current?.querySelector<HTMLButtonElement>(`[data-value="${value}"]`);
    if (btn) setThumb({ left: btn.offsetLeft, width: btn.offsetWidth });
  }, [value]);

  // re-measure when the value changes and whenever the control resizes (fonts loading, breakpoints)
  useLayoutEffect(() => {
    measure();
    const el = root.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [measure]);

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const i = options.findIndex((o) => o.value === value);
    const next = options[(i + step + options.length) % options.length];
    onChange(next.value);
    root.current?.querySelector<HTMLButtonElement>(`[data-value="${next.value}"]`)?.focus();
  };

  return (
    <div ref={root} className="segmented" role="radiogroup" aria-label={label} onKeyDown={onKey}>
      {thumb && <span className="segmented-thumb" style={{ transform: `translateX(${thumb.left}px)`, width: thumb.width }} aria-hidden />}
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" data-value={o.value} aria-checked={o.value === value}
          aria-label={o.label} tabIndex={o.value === value ? 0 : -1} onClick={() => onChange(o.value)}>
          <span className="seg-long">{o.label}</span>
          <span className="seg-short" aria-hidden>{o.short ?? o.label}</span>
        </button>
      ))}
    </div>
  );
}

/**
 * Where the student is in the flow: numbered dots joined by a line that fills in.
 * Pattern from 21st.dev steppers (Origin UI / ReUI): finished steps turn into a check.
 */
export function Stepper({ steps, current, label }: { steps: string[]; current: number; label: string }) {
  return (
    <ol className="stepper" aria-label={label}>
      {steps.map((s, i) => {
        const state = i < current ? "done" : i === current ? "current" : "todo";
        return (
          <li key={s} className={`step step-${state}`} aria-current={i === current ? "step" : undefined}>
            {i > 0 && <span className="step-line" aria-hidden />}
            <span className="step-dot" aria-hidden>
              {state === "done" ? <Check size={12} strokeWidth={3} /> : i + 1}
            </span>
            <span className="step-label">{s}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** The MathMind mark: a line of working in ink, with the broken point circled in red pen. */
export function Logo({ className = "logo" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="9" fill="var(--ink)" />
      <path d="M8 21.5 12.5 11l4 7 3-5 4.5 8.5" fill="none" stroke="var(--bg)" strokeWidth="2.4"
        strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="16.5" cy="18" r="5.2" fill="none" stroke="var(--pen-bright)" strokeWidth="2" />
    </svg>
  );
}

/**
 * A word underlined with a quick stroke of red pen, drawn in when it appears.
 * Pattern from 21st.dev's text-highlight components ("brush highlight"), done as one SVG path.
 */
export function PenUnderline({ children }: { children: ReactNode }) {
  return (
    <span className="pen-underline">
      {children}
      <svg viewBox="0 0 200 16" preserveAspectRatio="none" aria-hidden>
        <path d="M3 10.5C42 5.5 98 3.6 197 6.8M24 13.2c40-3.4 92-4.6 150-2.9" pathLength={1} />
      </svg>
    </span>
  );
}

/**
 * Circle something in red pen, the same hand-drawn ring as on the photo, drawn in when it appears.
 * Used for a wrong line when there is no photo position for it: typed working, or a line typed in the chat.
 */
export function Ringed({ children }: { children: ReactNode }) {
  return (
    <span className="ringed">
      {children}
      {/* sized in percentages, not a stretched viewBox: a stretched ring measures its "draw in" stroke
          before the stretch, so a wide one stops short and leaves its left side open */}
      <svg className="ringed-svg" aria-hidden>
        <ellipse className="ring" cx="50%" cy="50%" rx="49%" ry="46%" pathLength={1} />
      </svg>
    </span>
  );
}

/** Tutor text: `maths` in backticks becomes a styled chip, ^2 becomes a superscript. */
export function RichText({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <>
      {parts.map((p, i) => {
        if (!(p.startsWith("`") && p.endsWith("`") && p.length > 1)) return <span key={i}>{p}</span>;
        const pieces = p.slice(1, -1).split(/(\^\d+)/g);
        return (
          <code key={i} className="math">
            {pieces.map((q, j) => (q.startsWith("^") ? <sup key={j}>{q.slice(1)}</sup> : q))}
          </code>
        );
      })}
    </>
  );
}

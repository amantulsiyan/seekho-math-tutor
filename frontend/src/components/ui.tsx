/** Small building blocks shared by every screen. */
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { AlertCircle, AlertTriangle, Loader2 } from "lucide-react";
import type { LucideIcon } from "lucide-react";

type Variant = "primary" | "secondary" | "plain";

export function Button({ variant = "primary", icon: Icon, size, children, className = "", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; icon?: LucideIcon; size?: "sm" }) {
  return (
    <button type="button" className={`btn btn-${variant}${size ? ` btn-${size}` : ""} ${className}`} {...rest}>
      {Icon && <Icon size={size === "sm" ? 15 : 17} strokeWidth={2} aria-hidden />}
      {children && <span>{children}</span>}
    </button>
  );
}

export function IconButton({ icon: Icon, label, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button type="button" className="icon-btn" aria-label={label} title={label} {...rest}>
      <Icon size={17} strokeWidth={2} aria-hidden />
    </button>
  );
}

export function Card({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {title && <h2>{title}</h2>}
      {children}
    </section>
  );
}

export type StatusKind = "busy" | "error" | "warn";

export function Status({ kind, text }: { kind: StatusKind | null; text: string }) {
  if (!text || !kind) return <div className="status" aria-live="polite" />;
  const Icon = kind === "busy" ? Loader2 : kind === "error" ? AlertCircle : AlertTriangle;
  return (
    <div className={`status status-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon size={16} aria-hidden className={kind === "busy" ? "spin" : undefined} />
      <span>{text}</span>
    </div>
  );
}

/** The MathMind mark: a line of working with the broken point circled. */
export function Logo() {
  return (
    <svg className="logo" viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="8" fill="var(--accent)" />
      <path d="M8 21.5 12.5 11l4 7 3-5 4.5 8.5" fill="none" stroke="#fff" strokeWidth="2.4"
        strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="16.5" cy="18" r="5.2" fill="none" stroke="#ff6b61" strokeWidth="2" />
    </svg>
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

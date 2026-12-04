import { useRef, useState, type DragEvent } from "react";
import { ArrowRight, Camera, ChevronDown, Diff, Files, Keyboard, Parentheses } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { Strings } from "../i18n";
import { Button, PenUnderline, Status, type StatusKind } from "./ui";

interface Props {
  t: Strings;
  status: { kind: StatusKind | null; text: string };
  onPhoto: (file: File) => void;
  onSample: (name: string) => void;
  onTyped: (question: string, lines: string[]) => void;
}

const SAMPLES: { file: string; key: "sampleBracket" | "sampleSign" | "sampleTwo"; icon: LucideIcon }[] = [
  { file: "synthetic_dist_error.jpg", key: "sampleBracket", icon: Parentheses },
  { file: "synthetic_sign_error.jpg", key: "sampleSign", icon: Diff },
  { file: "two_questions.png", key: "sampleTwo", icon: Files },
];

/** Split a title so its last word can carry the red-pen underline, in any language. */
function splitTitle(title: string): [string, string] {
  const i = title.trimEnd().lastIndexOf(" ");
  return i < 0 ? ["", title] : [title.slice(0, i + 1), title.slice(i + 1)];
}

export function UploadStep({ t, status, onPhoto, onSample, onTyped }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [open, setOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [working, setWorking] = useState("");
  const busy = status.kind === "busy";
  const [lead, last] = splitTitle(t.uploadTitle);

  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files[0];
    if (f && !busy) onPhoto(f);
  };

  return (
    <div className="upload">
      <Sketches />
      <div className="hero">
        <h1>{lead}<PenUnderline><em>{last}</em></PenUnderline></h1>
        <p className="lead">{t.tagline}</p>
        <p className="lead-sub">{t.uploadBody}</p>
      </div>

      <label className={`page-sheet dropzone${over ? " over" : ""}${busy ? " busy" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)} onDrop={drop}>
        <input ref={input} type="file" accept="image/*" capture="environment" hidden disabled={busy}
          onChange={(e) => { const f = e.target.files?.[0]; if (f) onPhoto(f); e.target.value = ""; }} />
        <span className="dropzone-icon"><Camera size={22} strokeWidth={1.8} aria-hidden /></span>
        <span className="btn btn-primary dropzone-cta">{t.takePhoto}<ArrowRight size={16} strokeWidth={2.2} aria-hidden /></span>
        <span className="dropzone-hint">{t.fileHint}</span>
      </label>

      {!open && <Status kind={status.kind} text={status.text} />}

      <div className="samples-block">
        <p className="section-label">{t.sampleLabel}</p>
        <div className="samples">
          {SAMPLES.map(({ file, key, icon: Icon }) => (
            <button key={file} type="button" className="sample" disabled={busy} onClick={() => onSample(file)}>
              <Icon size={16} strokeWidth={2} aria-hidden />
              <span>{t[key]}</span>
            </button>
          ))}
        </div>
      </div>

      <div className={`disclosure${open ? " is-open" : ""}`}>
        <button type="button" className="disclosure-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Keyboard size={16} aria-hidden />
          <span>{t.typeInstead}</span>
          <ChevronDown size={16} className="chevron" aria-hidden />
        </button>
        {open && (
          <div className="card disclosure-body">
            <label className="field">
              <span>{t.question}</span>
              <textarea rows={2} value={question} placeholder={t.questionPlaceholder}
                onChange={(e) => setQuestion(e.target.value)} />
            </label>
            <label className="field">
              <span>{t.working}</span>
              <textarea rows={5} value={working} placeholder={"3x + 2 = 18\n3x = 16\nx = 16/3"}
                onChange={(e) => setWorking(e.target.value)} />
            </label>
            <div className="row end">
              <Button disabled={busy}
                onClick={() => onTyped(question.trim(), working.split("\n").map((l) => l.trim()).filter(Boolean))}>
                {t.check}
              </Button>
            </div>
            <Status kind={status.kind} text={status.text} />
          </div>
        )}
      </div>
    </div>
  );
}

/** Faint pencil sketches of school maths behind the hero: decoration only. */
function Sketches() {
  return (
    <div className="sketches" aria-hidden>
      <svg className="sk sk-triangle" viewBox="0 0 120 100">
        <path d="M10 90 L110 90 L10 12 Z" />
        <path d="M10 76 h14 v14" />
        <text x="54" y="99">a</text><text x="0" y="56">b</text><text x="62" y="46">c</text>
      </svg>
      <svg className="sk sk-circle" viewBox="0 0 110 110">
        <circle cx="55" cy="55" r="42" />
        <path d="M55 55 L90 32" /><circle cx="55" cy="55" r="2" className="dot" />
        <text x="70" y="40">r</text>
      </svg>
      <svg className="sk sk-curve" viewBox="0 0 160 110">
        <path d="M8 96 H152 M20 104 V6" />
        <path d="M30 20 Q80 190 130 20" />
      </svg>
      <span className="sk sk-eq sk-eq-1">x² + y² = r²</span>
      <span className="sk sk-eq sk-eq-2">2(x + 3) = 2x + 6</span>
      <span className="sk sk-eq sk-eq-3">a/b ÷ c/d</span>
    </div>
  );
}

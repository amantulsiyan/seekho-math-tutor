import { useRef, useState, type DragEvent } from "react";
import { ChevronDown, ChevronRight, Diff, Files, ImageUp, Keyboard, Parentheses, ScanLine } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { Strings } from "../i18n";
import { Button, Status, type StatusKind } from "./ui";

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

export function UploadStep({ t, status, onPhoto, onSample, onTyped }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [open, setOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [working, setWorking] = useState("");
  const busy = status.kind === "busy";

  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files[0];
    if (f && !busy) onPhoto(f);
  };

  return (
    <div className="upload">
      <div className="hero">
        <p className="eyebrow"><ScanLine size={14} strokeWidth={2.2} aria-hidden />{t.tagline}</p>
        <h1>{t.uploadTitle}</h1>
        <p className="lead">{t.uploadBody}</p>
      </div>

      <section className="card upload-card">
        <label className={`dropzone${over ? " over" : ""}${busy ? " busy" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)} onDrop={drop}>
          <input ref={input} type="file" accept="image/*" capture="environment" hidden disabled={busy}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) onPhoto(f); e.target.value = ""; }} />
          <span className="dropzone-icon"><ImageUp size={24} strokeWidth={1.8} aria-hidden /></span>
          <strong>{t.takePhoto}</strong>
          <span className="dropzone-hint">{t.fileHint}</span>
        </label>

        {!open && <Status kind={status.kind} text={status.text} />}

        <p className="section-label">{t.sampleLabel}</p>
        <div className="samples">
          {SAMPLES.map(({ file, key, icon: Icon }) => (
            <button key={file} type="button" className="sample" disabled={busy} onClick={() => onSample(file)}>
              <span className="sample-icon"><Icon size={17} strokeWidth={2} aria-hidden /></span>
              <span className="sample-name">{t[key]}</span>
              <ChevronRight size={16} className="sample-go" aria-hidden />
            </button>
          ))}
        </div>

        <div className={`disclosure${open ? " is-open" : ""}`}>
          <button type="button" className="disclosure-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
            <Keyboard size={16} aria-hidden />
            <span>{t.typeInstead}</span>
            <ChevronDown size={16} className="chevron" aria-hidden />
          </button>
          {open && (
            <div className="disclosure-body">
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
            </div>
          )}
        </div>
        {open && <Status kind={status.kind} text={status.text} />}
      </section>
    </div>
  );
}

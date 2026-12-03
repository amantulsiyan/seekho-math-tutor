import { useRef, useState, type DragEvent } from "react";
import { Camera, ChevronRight, Keyboard } from "lucide-react";
import type { Strings } from "../i18n";
import { Button, Card, Status, type StatusKind } from "./ui";

interface Props {
  t: Strings;
  status: { kind: StatusKind | null; text: string };
  onPhoto: (file: File) => void;
  onSample: (name: string) => void;
  onTyped: (question: string, lines: string[]) => void;
}

const SAMPLES = [
  { file: "synthetic_dist_error.jpg", key: "sampleBracket" },
  { file: "synthetic_sign_error.jpg", key: "sampleSign" },
  { file: "two_questions.png", key: "sampleTwo" },
] as const;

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
    if (f) onPhoto(f);
  };

  return (
    <Card className="narrow">
      <p className="eyebrow">{t.tagline}</p>
      <h1>{t.uploadTitle}</h1>
      <p className="muted lead">{t.uploadBody}</p>

      <label className={`dropzone${over ? " over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)} onDrop={drop}>
        <input ref={input} type="file" accept="image/*" capture="environment" hidden disabled={busy}
          onChange={(e) => { const f = e.target.files?.[0]; if (f) onPhoto(f); e.target.value = ""; }} />
        <span className="dropzone-icon"><Camera size={26} strokeWidth={1.75} aria-hidden /></span>
        <strong>{t.takePhoto}</strong>
        <span className="muted small">{t.fileHint}</span>
      </label>

      <div className="row">
        <span className="muted small">{t.sampleLabel}</span>
        {SAMPLES.map((s) => (
          <Button key={s.file} variant="secondary" size="sm" disabled={busy} onClick={() => onSample(s.file)}>
            {t[s.key]}
          </Button>
        ))}
      </div>

      <div className="disclosure">
        <button type="button" className="disclosure-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          <ChevronRight size={16} className="chevron" aria-hidden />
          <Keyboard size={16} aria-hidden />
          {t.typeInstead}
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
            <Button disabled={busy}
              onClick={() => onTyped(question.trim(), working.split("\n").map((l) => l.trim()).filter(Boolean))}>
              {t.check}
            </Button>
          </div>
        )}
      </div>

      <Status kind={status.kind} text={status.text} />
    </Card>
  );
}

import { useState } from "react";
import { Plus, X } from "lucide-react";
import type { Strings } from "../i18n";
import type { Extraction } from "../types";
import { PhotoMarker } from "./PhotoMarker";
import { Button, Card, IconButton, Status, type StatusKind } from "./ui";

interface Row { id: number; text: string; flagged: boolean; note: string | null }
interface Prob { question: string; rows: Row[] }

export interface ConfirmedProblem { question: string; steps: string[] }

interface Props {
  t: Strings;
  extraction: Extraction;
  imageUrl: string | null;
  status: { kind: StatusKind | null; text: string };
  onBack: () => void;
  onConfirm: (problems: ConfirmedProblem[]) => void;
}

let nextId = 0;
const row = (text = "", flagged = false, note: string | null = null): Row => ({ id: nextId++, text, flagged, note });
const fit = (el: HTMLTextAreaElement | null) => { if (el) { el.style.height = "auto"; el.style.height = `${el.scrollHeight}px`; } };

export function ConfirmStep({ t, extraction, imageUrl, status, onBack, onConfirm }: Props) {
  const [probs, setProbs] = useState<Prob[]>(() => extraction.problems.map((p) => ({
    question: p.question.text,
    rows: p.steps.map((s) => row(s.text, s.needs_confirm, s.parse_error)),
  })));
  const warnings = extraction.warnings.join(" ");
  const many = probs.length > 1;

  const patch = (pi: number, fn: (p: Prob) => Prob) => setProbs((ps) => ps.map((p, i) => (i === pi ? fn(p) : p)));
  const setQ = (pi: number, question: string) => patch(pi, (p) => ({ ...p, question }));
  const editRow = (pi: number, id: number, text: string) =>
    patch(pi, (p) => ({ ...p, rows: p.rows.map((r) => (r.id === id ? { ...r, text } : r)) }));
  const removeRow = (pi: number, id: number) =>
    patch(pi, (p) => ({ ...p, rows: p.rows.filter((r) => r.id !== id) }));
  const addRow = (pi: number) => patch(pi, (p) => ({ ...p, rows: [...p.rows, row()] }));

  const confirm = () => onConfirm(probs
    .map((p) => ({ question: p.question.trim(), steps: p.rows.map((r) => r.text.trim()).filter(Boolean) }))
    .filter((p) => p.question && p.steps.length));

  return (
    <div className="grid-2">
      {imageUrl && (
        <Card title={t.yourPhoto}>
          <PhotoMarker src={imageUrl} box={null} label="" />
        </Card>
      )}
      <Card title={t.confirmTitle}>
        <p className="muted small">{t.confirmBody}</p>
        {probs.map((p, pi) => (
          <div key={pi} className="sheet-group">
            {many && <p className="sheet-head">{`${t.question} ${pi + 1}`}</p>}
            <div className="sheet">
              <div className="sheet-row sheet-q">
                <span className="sheet-label">Q</span>
                <textarea ref={fit} rows={1} value={p.question} aria-label={`${t.question} ${pi + 1}`}
                  placeholder={t.questionPlaceholder}
                  onChange={(e) => { setQ(pi, e.target.value); fit(e.currentTarget); }} />
              </div>
              {p.rows.map((r, i) => (
                <div key={r.id} className={`sheet-row${r.flagged ? " flagged" : ""}`}>
                  <span className="sheet-label">{i + 1}</span>
                  <input value={r.text} onChange={(e) => editRow(pi, r.id, e.target.value)} aria-label={`Line ${i + 1}`} />
                  <IconButton icon={X} label={t.removeLine} onClick={() => removeRow(pi, r.id)} />
                  {r.flagged && <p className="sheet-note">{r.note || t.checkLine}</p>}
                </div>
              ))}
            </div>
            <Button variant="plain" size="sm" icon={Plus} onClick={() => addRow(pi)}>{t.addLine}</Button>
          </div>
        ))}
        <Status kind={status.kind ?? (warnings ? "warn" : null)} text={status.text || warnings} />
        <div className="row end">
          <Button variant="secondary" onClick={onBack}>{t.startOver}</Button>
          <Button disabled={status.kind === "busy"} onClick={confirm}>{t.confirmGo}</Button>
        </div>
      </Card>
    </div>
  );
}

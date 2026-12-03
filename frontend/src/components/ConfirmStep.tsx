import { useState } from "react";
import { Plus, X } from "lucide-react";
import type { Strings } from "../i18n";
import type { Extraction } from "../types";
import { PhotoMarker } from "./PhotoMarker";
import { Button, Card, IconButton, Status, type StatusKind } from "./ui";

interface Row { id: number; text: string; flagged: boolean; note: string | null }

interface Props {
  t: Strings;
  extraction: Extraction;
  imageUrl: string | null;
  status: { kind: StatusKind | null; text: string };
  onBack: () => void;
  onConfirm: (question: string, lines: string[]) => void;
}

let nextId = 0;

export function ConfirmStep({ t, extraction, imageUrl, status, onBack, onConfirm }: Props) {
  const [question, setQuestion] = useState(extraction.question.text);
  const [rows, setRows] = useState<Row[]>(() => extraction.steps.map((s) => ({
    id: nextId++, text: s.text, flagged: s.needs_confirm, note: s.parse_error,
  })));
  const warnings = extraction.warnings.join(" ");

  const edit = (id: number, text: string) => setRows((r) => r.map((x) => (x.id === id ? { ...x, text } : x)));
  const remove = (id: number) => setRows((r) => r.filter((x) => x.id !== id));
  const add = () => setRows((r) => [...r, { id: nextId++, text: "", flagged: false, note: null }]);

  return (
    <div className="grid-2">
      {imageUrl && (
        <Card title={t.yourPhoto}>
          <PhotoMarker src={imageUrl} box={null} label="" />
        </Card>
      )}
      <Card title={t.confirmTitle}>
        <p className="muted small">{t.confirmBody}</p>
        <label className="field">
          <span>{t.question}</span>
          <textarea rows={2} value={question} onChange={(e) => setQuestion(e.target.value)} />
        </label>
        <ol className="line-list">
          {rows.map((r, i) => (
            <li key={r.id} className={r.flagged ? "flagged" : undefined}>
              <span className="line-num">{i + 1}</span>
              <input value={r.text} onChange={(e) => edit(r.id, e.target.value)} aria-label={`Line ${i + 1}`} />
              <IconButton icon={X} label={t.removeLine} onClick={() => remove(r.id)} />
              {r.flagged && <p className="line-note">{r.note || t.checkLine}</p>}
            </li>
          ))}
        </ol>
        <Button variant="plain" size="sm" icon={Plus} onClick={add}>{t.addLine}</Button>
        <Status kind={status.kind ?? (warnings ? "warn" : null)} text={status.text || warnings} />
        <div className="row end">
          <Button variant="secondary" onClick={onBack}>{t.startOver}</Button>
          <Button disabled={status.kind === "busy"}
            onClick={() => onConfirm(question.trim(), rows.map((r) => r.text.trim()).filter(Boolean))}>
            {t.confirmGo}
          </Button>
        </div>
      </Card>
    </div>
  );
}

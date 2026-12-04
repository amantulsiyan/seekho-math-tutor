import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowUp, CircleHelp, Lightbulb, Loader2, PenLine, RotateCcw, Square, Volume2 } from "lucide-react";
import { levelLabel, type Strings } from "../i18n";
import type { Box, Message, ReplyKind, TutorState } from "../types";
import type { SpeechState } from "../speech";
import { PhotoMarker } from "./PhotoMarker";
import { Button, Card, Logo, RichText } from "./ui";

interface Props {
  t: Strings;
  question: string;
  lines: string[];
  imageUrl: string | null;
  boxes: (Box | null)[];
  messages: Message[];
  state: TutorState;
  waiting: boolean;
  onSend: (kind: ReplyKind, content?: string) => void;
  onRestart: () => void;
  voice: Voice | null;      // null when read-aloud is not available
}

export interface Voice {
  state: SpeechState;
  speak: (id: string, text: string) => void;
  stop: () => void;
}

export function TutorStep({ t, question, lines, imageUrl, boxes, messages, state, waiting, onSend, onRestart, voice }: Props) {
  const bad = state.phase === "fix" ? state.bad_line : null;
  const done = state.phase === "done";
  const total = state.problems_total ?? 1;

  return (
    <div className="tutor-layout">
      <Card title={t.yourWorking} icon={PenLine} className="work-card sticky-card"
        aside={total > 1 ? <span className="progress">{`${t.question} ${state.problem} / ${total}`}</span> : undefined}>
        {imageUrl
          ? <PhotoMarker src={imageUrl} box={bad !== null ? boxes[bad] ?? null : null} label={t.lookHere} />
          : <TypedWorking question={question} lines={lines} bad={bad} label={t.lookHere} />}
      </Card>
      <section className="card chat-card">
        <header className="chat-head">
          <Logo className="avatar" />
          <h2>{t.tutor}</h2>
        </header>
        <ChatLog t={t} messages={messages} waiting={waiting} voice={voice} />
        <Composer t={t} state={state} disabled={done || waiting} onSend={onSend} onRestart={onRestart} />
      </section>
    </div>
  );
}

/** Typed solutions have no photo, so show the lines and circle the wrong one. */
function TypedWorking({ question, lines, bad, label }: { question: string; lines: string[]; bad: number | null; label: string }) {
  return (
    <div className="typed-working">
      <p className="typed-question">{question}</p>
      <ol>
        {lines.map((l, i) => (
          <li key={i} className={i === bad ? "is-bad" : undefined}>
            <span className="line-num">{i + 1}</span>
            <span className="typed-line">{l}</span>
            {i === bad && <span className="typed-tag">{label}</span>}
          </li>
        ))}
      </ol>
    </div>
  );
}

function ChatLog({ t, messages, waiting, voice }: { t: Strings; messages: Message[]; waiting: boolean; voice: Voice | null }) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [messages.length, waiting]);
  let lastTutor = -1;
  messages.forEach((m, i) => { if (m.role === "tutor") lastTutor = i; });
  return (
    <div className="chat" aria-live="polite">
      {messages.map((m, i) => {
        const tutor = m.role === "tutor";
        const tag = tutor ? levelLabel(m.level) : null;
        // a new avatar only where the tutor starts speaking, so a run of messages reads as one turn
        const first = tutor && messages[i - 1]?.role !== "tutor";
        return (
          <div key={i} className={`msg msg-${m.role}${i === lastTutor ? " is-latest" : ""}`}>
            {tutor && (first ? <Logo className="avatar" /> : <span className="avatar-gap" aria-hidden />)}
            <div className="msg-body">
              <div className={`bubble bubble-${m.role}`}>
                {tag && <div className="bubble-tag">{tag}</div>}
                <RichText text={m.text} />
              </div>
              {voice && tutor && (
                <div className="msg-actions"><SpeakButton t={t} id={String(i)} text={m.text} voice={voice} /></div>
              )}
            </div>
          </div>
        );
      })}
      {waiting && (
        <div className="msg msg-tutor">
          {messages[messages.length - 1]?.role === "tutor" ? <span className="avatar-gap" aria-hidden /> : <Logo className="avatar" />}
          <div className="bubble bubble-tutor typing" aria-label="Tutor is typing"><i /><i /><i /></div>
        </div>
      )}
      <div ref={end} />
    </div>
  );
}

function Composer({ t, state, disabled, onSend, onRestart }:
  { t: Strings; state: TutorState; disabled: boolean; onSend: Props["onSend"]; onRestart: () => void }) {
  const [value, setValue] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { if (!disabled) input.current?.focus(); }, [disabled]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = value.trim();
    if (!v || disabled) return;
    setValue("");
    const isMath = v.includes("=") || state.expect === "number" || /^[-\d\s./]+$/.test(v);
    onSend(isMath ? "line" : "text", v);
  };

  const placeholder = state.phase === "done" ? t.done
    : state.expect === "number" ? t.placeholderNumber
    : state.phase === "transfer" ? t.placeholderFinal : t.placeholderLine;

  return (
    <div className="composer">
      <form className="composer-input" onSubmit={submit}>
        <input ref={input} value={value} onChange={(e) => setValue(e.target.value)} placeholder={placeholder}
          disabled={disabled} autoComplete="off" aria-label={placeholder} />
        <button type="submit" className="send-btn" disabled={disabled || !value.trim()} aria-label={t.send} title={t.send}>
          <ArrowUp size={18} strokeWidth={2.4} aria-hidden />
        </button>
      </form>
      <div className="composer-actions">
        <Button variant="secondary" size="sm" icon={Lightbulb} className="chip" disabled={disabled} onClick={() => onSend("hint")}>{t.hint}</Button>
        <Button variant="secondary" size="sm" icon={CircleHelp} className="chip" disabled={disabled} onClick={() => onSend("confused")}>{t.confused}</Button>
        <Button variant="plain" size="sm" icon={RotateCcw} className="push-right" onClick={onRestart}>{t.newProblem}</Button>
      </div>
    </div>
  );
}

/** Play / stop one tutor message. Shows a spinner while the audio is being made. */
function SpeakButton({ t, id, text, voice }: { t: Strings; id: string; text: string; voice: Voice }) {
  const mine = voice.state.id === id;
  const phase = mine ? voice.state.phase : "idle";
  const Icon = phase === "loading" ? Loader2 : phase === "playing" ? Square : Volume2;
  const label = phase === "idle" ? t.readAloud : phase === "loading" ? t.loadingAudio : t.stopReading;
  return (
    <button type="button" className={`speak-btn${phase !== "idle" ? " is-active" : ""}`} aria-label={label} title={label}
      onClick={() => (phase === "idle" ? voice.speak(id, text) : voice.stop())}>
      <Icon size={14} strokeWidth={2.2} aria-hidden className={phase === "loading" ? "spin" : undefined}
        fill={phase === "playing" ? "currentColor" : "none"} />
    </button>
  );
}

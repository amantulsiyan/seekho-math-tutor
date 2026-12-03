import { useCallback, useState } from "react";
import { api } from "./api";
import { ConfirmStep } from "./components/ConfirmStep";
import { Header } from "./components/Header";
import { TutorStep } from "./components/TutorStep";
import { UploadStep } from "./components/UploadStep";
import type { StatusKind } from "./components/ui";
import { useLang, useTheme } from "./hooks";
import { strings } from "./i18n";
import type { Box, Extraction, Message, ReplyKind, TutorState } from "./types";

type Status = { kind: StatusKind | null; text: string };
const idle: Status = { kind: null, text: "" };

interface Session {
  id: string;
  question: string;
  lines: string[];
  messages: Message[];
  state: TutorState;
}

export default function App() {
  const { dark, toggle } = useTheme();
  const { lang, setLang } = useLang();
  const t = strings(lang);

  const [step, setStep] = useState<"upload" | "confirm" | "tutor">("upload");
  const [status, setStatus] = useState<Status>(idle);
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [extraction, setExtraction] = useState<Extraction | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [waiting, setWaiting] = useState(false);

  const fail = (e: unknown) => setStatus({ kind: "error", text: e instanceof Error ? e.message : String(e) });

  const analyse = useCallback(async (file: File) => {
    setStatus({ kind: "busy", text: t.reading });
    setImageUrl((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(file); });
    try {
      const ex = await api.analyze(file);
      setExtraction(ex);
      setStatus(idle);
      setStep("confirm");
    } catch (e) { fail(e); }
  }, [t.reading]);

  const start = async (question: string, lines: string[], fromPhoto: boolean) => {
    if (!question || !lines.length) return setStatus({ kind: "error", text: t.needInput });
    if (!fromPhoto) setImageUrl(null);
    setStatus({ kind: "busy", text: t.checking });
    try {
      const r = await api.start(question, lines, lang);
      setSession({ id: r.session_id, question, lines, messages: r.messages, state: r.state });
      setStatus(idle);
      setStep("tutor");
    } catch (e) { fail(e); }
  };

  const send = async (kind: ReplyKind, content = "") => {
    if (!session) return;
    const said = content || (kind === "hint" ? t.askHint : t.sayConfused);
    setSession({ ...session, messages: [...session.messages, { role: "student", text: said }] });
    setWaiting(true);
    try {
      const r = await api.respond(session.id, kind, content, lang);
      setSession((s) => s && { ...s, messages: [...s.messages, ...r.messages], state: r.state });
    } catch (e) {
      setSession((s) => s && { ...s, messages: [...s.messages, { role: "tutor", text: (e as Error).message }] });
    } finally {
      setWaiting(false);
    }
  };

  const reset = () => {
    setSession(null);
    setExtraction(null);
    setStatus(idle);
    setStep("upload");
  };

  // boxes only line up with the photo when the student kept the same number of lines
  const boxes: (Box | null)[] = extraction && session && extraction.steps.length === session.lines.length
    ? extraction.steps.map((s) => s.box) : [];

  return (
    <>
      <Header t={t} lang={lang} onLang={setLang} dark={dark} onToggleTheme={toggle} />
      <main className="page" key={step}>
        {step === "upload" && (
          <UploadStep t={t} status={status} onPhoto={analyse}
            onSample={async (name) => { try { analyse(await api.sample(name)); } catch (e) { fail(e); } }}
            onTyped={(q, l) => start(q, l, false)} />
        )}
        {step === "confirm" && extraction && (
          <ConfirmStep t={t} extraction={extraction} imageUrl={imageUrl} status={status}
            onBack={reset} onConfirm={(q, l) => start(q, l, true)} />
        )}
        {step === "tutor" && session && (
          <TutorStep t={t} question={session.question} lines={session.lines} imageUrl={imageUrl} boxes={boxes}
            messages={session.messages} state={session.state} waiting={waiting} onSend={send} onRestart={reset} />
        )}
      </main>
      <footer className="footer muted small">{t.footer}</footer>
    </>
  );
}

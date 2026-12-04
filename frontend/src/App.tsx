import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { ConfirmStep, type ConfirmedProblem } from "./components/ConfirmStep";
import { Header } from "./components/Header";
import { TutorStep } from "./components/TutorStep";
import { UploadStep } from "./components/UploadStep";
import type { StatusKind } from "./components/ui";
import { useAutoRead, useLang, useTheme } from "./hooks";
import { useSpeech } from "./speech";
import { strings } from "./i18n";
import type { Box, Extraction, Lang, Message, ReplyKind, TutorState } from "./types";

type Status = { kind: StatusKind | null; text: string };
const idle: Status = { kind: null, text: "" };

interface Session {
  id: string;
  question: string;        // the question currently being worked on (updates as a page advances)
  lines: string[];
  messages: Message[];
  state: TutorState;
  multi: boolean;          // a multi-question page: show typed working per question, not the photo
}

export default function App() {
  const { dark, toggle } = useTheme();
  const { lang, setLang } = useLang();
  const t = strings(lang);
  const { autoRead, toggleAutoRead } = useAutoRead();
  const speech = useSpeech(lang);
  // read-aloud languages depend on the keys set on the server (Deepgram has no Hindi voice)
  const [ttsLangs, setTtsLangs] = useState<Lang[]>([]);
  useEffect(() => { api.config().then((c) => setTtsLangs(c.tts_langs ?? [])).catch(() => setTtsLangs([])); }, []);
  const ttsAvailable = ttsLangs.includes(lang);

  /** Auto read-aloud: speak the tutor messages that just arrived, as one clip. */
  const readNew = (offset: number, fresh: Message[]) => {
    if (!ttsAvailable || !autoRead) return;
    const tutor = fresh.map((m, i) => ({ m, i: offset + i })).filter((x) => x.m.role === "tutor");
    if (tutor.length) speech.speak(String(tutor[tutor.length - 1].i), tutor.map((x) => x.m.text).join(" "));
  };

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

  const start = async (problems: ConfirmedProblem[], fromPhoto: boolean) => {
    if (!problems.length) return setStatus({ kind: "error", text: t.needInput });
    if (!fromPhoto) setImageUrl(null);
    const multi = problems.length > 1;
    setStatus({ kind: "busy", text: t.checking });
    try {
      const r = multi ? await api.startPage(problems, lang)
        : await api.start(problems[0].question, problems[0].steps, lang);
      setSession({ id: r.session_id, question: r.question, lines: r.lines, messages: r.messages, state: r.state, multi });
      setStatus(idle);
      setStep("tutor");
      readNew(0, r.messages);
    } catch (e) { fail(e); }
  };

  const send = async (kind: ReplyKind, content = "") => {
    if (!session) return;
    const said = content || (kind === "hint" ? t.askHint : t.sayConfused);
    speech.stop();
    const offset = session.messages.length + 1;
    setSession({ ...session, messages: [...session.messages, { role: "student", text: said }] });
    setWaiting(true);
    try {
      const r = await api.respond(session.id, kind, content, lang);
      setSession((s) => s && { ...s, messages: [...s.messages, ...r.messages], state: r.state, question: r.question, lines: r.lines });
      readNew(offset, r.messages);
    } catch (e) {
      setSession((s) => s && { ...s, messages: [...s.messages, { role: "tutor", text: (e as Error).message }] });
    } finally {
      setWaiting(false);
    }
  };

  const reset = () => {
    speech.stop();
    setSession(null);
    setExtraction(null);
    setStatus(idle);
    setStep("upload");
  };

  // the photo + red ring only make sense for a single question whose line count is unchanged
  const single = !!extraction && extraction.problems.length === 1;
  const boxes: (Box | null)[] = single && session && extraction!.problems[0].steps.length === session.lines.length
    ? extraction!.problems[0].steps.map((s) => s.box) : [];

  return (
    <>
      <Header t={t} step={["upload", "confirm", "tutor"].indexOf(step)} lang={lang} onLang={setLang} dark={dark} onToggleTheme={toggle}
        ttsAvailable={ttsAvailable} autoRead={autoRead} onToggleAutoRead={() => { if (autoRead) speech.stop(); toggleAutoRead(); }} />
      <main className="page" key={step}>
        {step === "upload" && (
          <UploadStep t={t} status={status} onPhoto={analyse}
            onSample={async (name) => { try { analyse(await api.sample(name)); } catch (e) { fail(e); } }}
            onTyped={(q, l) => start([{ question: q, steps: l }], false)} />
        )}
        {step === "confirm" && extraction && (
          <ConfirmStep t={t} extraction={extraction} imageUrl={imageUrl} status={status}
            onBack={reset} onConfirm={(problems) => start(problems, true)} />
        )}
        {step === "tutor" && session && (
          <TutorStep t={t} question={session.question} lines={session.lines}
            imageUrl={session.multi ? null : imageUrl} boxes={boxes}
            messages={session.messages} state={session.state} waiting={waiting} onSend={send} onRestart={reset}
            voice={ttsAvailable ? speech : null} />
        )}
      </main>
      <footer className="footer">{t.footer}</footer>
    </>
  );
}

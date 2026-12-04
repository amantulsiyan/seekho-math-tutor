import type { Extraction, Lang, ReplyKind, Turn } from "./types";

export class ApiError extends Error {}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (body as { detail?: unknown }).detail;
    throw new ApiError(typeof detail === "string" ? detail : res.status === 422 ? "Please check your input." : `Error ${res.status}`);
  }
  return body as T;
}

const json = (data: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});

export const api = {
  analyze(file: File) {
    const fd = new FormData();
    fd.append("photos", file);
    return call<Extraction>("/api/analyze", { method: "POST", body: fd });
  },
  start(question: string, steps: string[], lang: Lang) {
    return call<Turn>("/api/start", json({ question, steps, lang }));
  },
  startPage(problems: { question: string; steps: string[] }[], lang: Lang) {
    return call<Turn>("/api/start_page", json({ problems: problems.map(({ question, steps }) => ({ question, steps })), lang }));
  },
  respond(sessionId: string, kind: ReplyKind, content: string, lang: Lang) {
    return call<Turn>("/api/respond", json({ session_id: sessionId, kind, content, lang }));
  },
  config() {
    return call<{ tts: boolean; tts_langs: Lang[] }>("/api/config");
  },
  /** Register a message for read-aloud; returns the URL that streams its MP3. */
  async ttsUrl(text: string, lang: Lang): Promise<string> {
    const r = await call<{ url: string }>("/api/tts", json({ text, lang }));
    return r.url;
  },
  async sample(name: string): Promise<File> {
    const r = await fetch(`/samples/${name}`);
    if (!r.ok) throw new ApiError("Couldn't load the sample.");
    return new File([await r.blob()], name, { type: "image/jpeg" });
  },
};

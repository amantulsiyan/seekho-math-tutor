/** Shapes returned by the FastAPI backend (app/main.py). */

export type Box = [number, number, number, number]; // x0, y0, x1, y1 in 0..1000

export interface ReadLine {
  text: string;
  confidence: number;
  box: Box | null;
  parse_ok: boolean;
  parse_error: string | null;
  needs_confirm: boolean;
}

export interface Extraction {
  question: ReadLine;
  steps: ReadLine[];
  notes: string;
  warnings: string[];
  from_cache: boolean;
}

export type Phase = "fix" | "finish" | "transfer" | "done";

export interface TutorState {
  phase: Phase;
  mode: "normal" | "scaffold";
  expect: "line" | "number" | "practice" | null;
  bad_line: number | null;
  engine?: "llm";
  hints_used: number;
}

export interface Message {
  role: "tutor" | "student";
  text: string;
  level?: string | null;
  highlight?: number | null;
}

export interface Turn {
  session_id: string;
  messages: Message[];
  state: TutorState;
}

export type Lang = "en" | "hi" | "hinglish";
export type ReplyKind = "line" | "text" | "hint" | "confused";

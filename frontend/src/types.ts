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

export interface Problem {
  question: ReadLine;
  steps: ReadLine[];
}

export interface Extraction {
  problems: Problem[];
  notes: string;
  warnings: string[];
  from_cache: boolean;
}

export type Phase = "fix" | "finish" | "transfer" | "done";

export interface TutorState {
  phase: Phase;
  mode: "normal" | "scaffold";
  expect: "line" | "number" | "practice" | null;
  bad_line: number | null;  // the first wrong line of the working, 0-based
  bad_text?: string | null; // a wrong line the student typed in the chat, as they wrote it
  engine?: "llm";
  hints_used: number;
  problem?: number;         // 1-based index of the question being worked on, on a multi-question page
  problems_total?: number;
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
  question: string;         // the question currently being worked on
  lines: string[];          // and its working lines
}

export type Lang = "en" | "hi" | "hinglish";
export type ReplyKind = "line" | "text" | "hint" | "confused";

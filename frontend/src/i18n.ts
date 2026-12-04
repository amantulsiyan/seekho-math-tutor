import type { Lang } from "./types";

/** Fixed UI labels. Tutor messages are translated on the server, with the maths protected. */
const en = {
  tagline: "Finds the one line where your thinking broke, and helps you fix it yourself.",
  uploadTitle: "Show me your solution",
  uploadBody: "Take a photo of the question and your working. Equations and word problems both work.",
  takePhoto: "Take or upload a photo",
  fileHint: "JPG or PNG, up to 12 MB",
  sampleLabel: "No photo handy? Try a sample:",
  sampleBracket: "Bracket mistake",
  sampleSign: "Sign mistake",
  sampleTwo: "Two questions",
  typeInstead: "Or type it instead",
  question: "Question",
  questionPlaceholder: "e.g. 3(x + 2) = 18, or a word problem",
  working: "Your working, one line per row",
  check: "Check my solution",
  reading: "Reading your handwriting…",
  checking: "Checking every step…",
  yourPhoto: "Your photo",
  confirmTitle: "Is this what you wrote?",
  confirmBody: "Here's your work exactly as written — mistakes and all. Fix anything I misread, but leave your maths as it is. That's what we'll work on together.",
  addLine: "Add a line",
  removeLine: "Remove line",
  checkLine: "Check I read this line right.",
  startOver: "Start over",
  confirmGo: "Yes, check my solution",
  yourWorking: "Your working",
  send: "Send",
  hint: "Hint",
  confused: "I'm confused",
  newProblem: "New problem",
  askHint: "Hint, please",
  sayConfused: "I'm confused",
  placeholderLine: "Type your corrected line, or ask a question",
  placeholderNumber: "Type the number you get",
  placeholderFinal: "Type your final answer",
  needInput: "Add the question and at least one line of working.",
  done: "All done. Upload a new problem to keep practising.",
  footer: "Every equation step is checked by code (SymPy). The AI reads your handwriting and explains, but never gives you the final answer.",
  lookHere: "Check this line",
  toDark: "Switch to dark mode",
  toLight: "Switch to light mode",
  language: "Language",
  readAloud: "Read aloud",
  stopReading: "Stop reading",
  loadingAudio: "Preparing audio",
  autoReadOn: "Turn off auto read-aloud",
  autoReadOff: "Read new messages aloud automatically",
};
export type Strings = typeof en;

const hi: Partial<Strings> = {
  tagline: "आपकी सोच कहाँ गड़बड़ हुई, वो एक लाइन ढूँढता है, और आपको खुद ठीक करने में मदद करता है।",
  uploadTitle: "अपना हल दिखाइए",
  uploadBody: "सवाल और अपने हल की एक फ़ोटो लीजिए। समीकरण और शब्द-प्रश्न दोनों चलेंगे।",
  takePhoto: "फ़ोटो लें या अपलोड करें",
  sampleLabel: "फ़ोटो नहीं है? एक नमूना आज़माएँ:",
  typeInstead: "या टाइप करें",
  question: "सवाल",
  working: "आपका हल, हर पंक्ति में एक लाइन",
  check: "मेरा हल जाँचें",
  yourPhoto: "आपकी फ़ोटो",
  confirmTitle: "क्या आपने यही लिखा था?",
  startOver: "फिर से शुरू करें",
  confirmGo: "हाँ, मेरा हल जाँचें",
  yourWorking: "आपका हल",
  send: "भेजें",
  hint: "संकेत",
  confused: "समझ नहीं आया",
  newProblem: "नया सवाल",
  askHint: "संकेत दीजिए",
  sayConfused: "समझ नहीं आया",
};

const hinglish: Partial<Strings> = {
  tagline: "Aapki soch kahan galat hui, woh ek line dhoondhta hai, aur aapko khud theek karne mein help karta hai.",
  uploadTitle: "Apna solution dikhao",
  uploadBody: "Question aur apne attempt ki ek photo lo. Equations aur word problems dono chalenge.",
  takePhoto: "Photo lo ya upload karo",
  sampleLabel: "Photo nahi hai? Ek sample try karo:",
  typeInstead: "Ya type karo",
  working: "Aapka kaam, har row mein ek line",
  check: "Mera kaam check karo",
  yourPhoto: "Aapki photo",
  confirmTitle: "Kya aapne yahi likha tha?",
  startOver: "Phir se shuru karo",
  confirmGo: "Haan, check karo",
  yourWorking: "Aapka kaam",
  send: "Bhejo",
  hint: "Hint do",
  confused: "Samajh nahi aaya",
  newProblem: "Naya question",
  askHint: "Hint do please",
  sayConfused: "Samajh nahi aaya",
};

const tables: Record<Lang, Partial<Strings>> = { en, hi, hinglish };

export function strings(lang: Lang): Strings {
  return { ...en, ...tables[lang] };
}

export const LANG_NAMES: Record<Lang, string> = { en: "English", hi: "हिन्दी", hinglish: "Hinglish" };

/** Small label above a tutor message, from the hint level the server sent. */
export function levelLabel(level: string | null | undefined): string | null {
  if (!level) return null;
  const named: Record<string, string> = {
    L0: "Where to look", MICRO: "Small calculation", PRACTICE: "Easier practice", TRANSFER: "New problem",
  };
  if (named[level]) return named[level];
  const m = /^L(\d)$/.exec(level);
  return m ? `Hint ${m[1]}` : null;
}

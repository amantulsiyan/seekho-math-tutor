// MathMind front end: upload -> confirm lines -> tutor chat. No framework, no build step.
const $ = (id) => document.getElementById(id);
const S = { imageUrl: null, boxes: [], lines: [], sessionId: null, state: null,
  lang: localStorage.getItem("lang") || "en" };

// Fixed UI labels. Tutor messages are translated on the server (maths protected).
const T = {
  hi: {
    tag: "आपकी सोच कहाँ गड़बड़ हुई, वो एक लाइन ढूँढता है, और आपको खुद ठीक करने में मदद करता है।",
    h_upload: "अपना हल दिखाइए", p_upload: "सवाल और अपने हल की एक फ़ोटो लीजिए। एक फ़ोटो काफ़ी है।",
    take_photo: "फ़ोटो लें या अपलोड करें", sample: "फ़ोटो नहीं है? एक नमूना आज़माएँ:",
    type_instead: "या टाइप करें", check: "मेरा हल जाँचें", your_photo: "आपकी फ़ोटो",
    is_this: "क्या आपने यही लिखा था?", start_over: "फिर से शुरू करें", yes_check: "हाँ, मेरा हल जाँचें",
    your_working: "आपका हल", send: "भेजें", hint: "💡 संकेत", confused: "😕 समझ नहीं आया",
    new_problem: "नया सवाल", thinking: "ट्यूटर क्या सोच रहा है", ladder: "संकेत की सीढ़ी", why: "मैंने ऐसा क्यों किया",
  },
  hinglish: {
    tag: "Aapki soch kahan galat hui, woh ek line dhoondhta hai, aur aapko khud theek karne mein help karta hai.",
    h_upload: "Apna solution dikhao", p_upload: "Question aur apne attempt ki ek photo lo. Ek photo kaafi hai.",
    take_photo: "Photo lo ya upload karo", sample: "Photo nahi hai? Ek sample try karo:",
    type_instead: "Ya type karo", check: "Mera kaam check karo", your_photo: "Aapki photo",
    is_this: "Kya aapne yahi likha tha?", start_over: "Phir se shuru karo", yes_check: "Haan, check karo",
    your_working: "Aapka kaam", send: "Bhejo", hint: "💡 Hint do", confused: "😕 Samajh nahi aaya",
    new_problem: "Naya question", thinking: "Tutor kya soch raha hai", ladder: "Hint ladder", why: "Maine aisa kyun kiya",
  },
};
const EN = {};
document.querySelectorAll("[data-t]").forEach((el) => (EN[el.dataset.t] = el.textContent));
function applyLang() {
  document.documentElement.lang = S.lang === "hi" ? "hi" : "en";
  document.querySelectorAll("[data-t]").forEach((el) => {
    el.textContent = (T[S.lang] || {})[el.dataset.t] || EN[el.dataset.t];
  });
}
$("lang").value = S.lang;
$("lang").addEventListener("change", (e) => {
  S.lang = e.target.value; localStorage.setItem("lang", S.lang); applyLang();
});
applyLang();

const LEVEL_NAMES = {
  L0: "Point at the line", L1: "Show the contradiction", L2: "Ask about the idea",
  L3: "Similar example", L4: "Fill the blank", L5: "Show the corrected step",
  MICRO: "Small calculation", PRACTICE: "Easier practice",
};
const PHASES = { fix: "Fixing the wrong step", finish: "Finishing the answer",
  transfer: "Checking with a new problem", done: "Done" };

// ---------- helpers ----------
function show(step) {
  for (const s of ["upload", "confirm", "tutor"]) $(`step-${s}`).classList.toggle("hidden", s !== step);
}
function esc(t) {
  return String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
// `maths` in backticks -> styled chip; ^2 -> superscript
function rich(t) {
  return esc(t).replace(/`([^`]+)`/g, (_, m) =>
    `<code class="m">${m.replace(/\^(\d+)/g, "<sup>$1</sup>")}</code>`);
}
function status(el, text, cls = "") { el.textContent = text || ""; el.className = `status ${cls}`; }
async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail ? (typeof body.detail === "string" ? body.detail : "Please check your input.") : `Error ${r.status}`);
  return body;
}

// ---------- photo with line boxes ----------
function renderPhoto(el, highlight = null) {
  el.innerHTML = "";
  if (!S.imageUrl) { el.classList.add("hidden"); return; }
  el.classList.remove("hidden");
  const img = document.createElement("img");
  img.src = S.imageUrl; img.alt = "Your working";
  el.appendChild(img);
  S.boxes.forEach((b, i) => {
    if (!b) return;
    const d = document.createElement("div");
    d.className = "box" + (i === highlight ? " bad" : "");
    Object.assign(d.style, { left: b[0] / 10 + "%", top: b[1] / 10 + "%",
      width: (b[2] - b[0]) / 10 + "%", height: (b[3] - b[1]) / 10 + "%" });
    if (i === highlight) d.innerHTML = `<span>check this line</span>`;
    el.appendChild(d);
  });
}

// ---------- step 1: upload ----------
async function analyze(file) {
  const st = $("upload-status");
  status(st, "Reading your handwriting…", "busy");
  S.imageUrl = URL.createObjectURL(file);
  const fd = new FormData(); fd.append("photos", file);
  try {
    const ex = await api("/api/analyze", { method: "POST", body: fd });
    status(st, "");
    openConfirm(ex);
  } catch (e) { status(st, e.message, "err"); }
}
$("file").addEventListener("change", (e) => e.target.files[0] && analyze(e.target.files[0]));
const drop = $("drop");
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over");
  if (e.dataTransfer.files[0]) analyze(e.dataTransfer.files[0]); });
document.querySelectorAll("[data-sample]").forEach((b) => b.addEventListener("click", async () => {
  const r = await fetch(`/samples/${b.dataset.sample}`);
  analyze(new File([await r.blob()], b.dataset.sample, { type: "image/jpeg" }));
}));
$("typed-go").addEventListener("click", () => {
  S.imageUrl = null; S.boxes = [];
  const lines = $("typed-steps").value.split("\n").map((l) => l.trim()).filter(Boolean);
  startTutor($("typed-q").value.trim(), lines, $("upload-status"));
});

// ---------- step 2: confirm ----------
function lineRow(text = "", flagged = false, note = "") {
  const row = document.createElement("div");
  row.className = "line-row" + (flagged ? " flag" : "");
  row.innerHTML = `<span class="num"></span><input value="${esc(text)}">
    <button class="ghost small x" title="Remove line">✕</button>
    ${flagged ? `<div class="note">${esc(note || "Please check I read this line right.")}</div>` : ""}`;
  row.querySelector(".x").addEventListener("click", () => { row.remove(); renumber(); });
  return row;
}
function renumber() {
  [...$("confirm-lines").children].forEach((r, i) => (r.querySelector(".num").textContent = i + 1));
}
function openConfirm(ex) {
  S.boxes = ex.steps.map((s) => s.box);
  $("confirm-q").value = ex.question.text;
  const box = $("confirm-lines"); box.innerHTML = "";
  ex.steps.forEach((s) => box.appendChild(lineRow(s.text, s.needs_confirm, s.parse_error)));
  renumber();
  status($("confirm-warn"), (ex.warnings || []).join(" "), "warn");
  renderPhoto($("photo-confirm"));
  show("confirm");
}
$("add-line").addEventListener("click", () => { $("confirm-lines").appendChild(lineRow()); renumber(); });
$("back").addEventListener("click", reset);
$("confirm-go").addEventListener("click", () => {
  const lines = [...$("confirm-lines").querySelectorAll("input")].map((i) => i.value.trim()).filter(Boolean);
  startTutor($("confirm-q").value.trim(), lines, $("confirm-warn"));
});

// ---------- step 3: tutor ----------
async function startTutor(question, lines, statusEl) {
  if (!question || !lines.length) return status(statusEl, "Please give the question and at least one line.", "err");
  status(statusEl, "Checking every step…", "busy");
  try {
    const r = await api("/api/start", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, steps: lines, lang: S.lang }) });
    status(statusEl, "");
    S.sessionId = r.session_id; S.lines = lines; S.question = question;
    S.origBad = r.state.bad_line; S.accepted = []; S.lastAnchor = r.state.anchor;
    $("chat").innerHTML = "";
    show("tutor");
    handleTurn(r);
  } catch (e) { status(statusEl, e.message, "err"); }
}

function handleTurn(r) {
  S.state = r.state;
  // remember each new line the tutor accepted, to show the corrected working
  if (r.state.anchor && r.state.anchor !== S.lastAnchor && r.state.phase !== "fix") {
    S.accepted.push(r.state.anchor); S.lastAnchor = r.state.anchor;
  }
  r.messages.forEach((m) => addMsg(m));
  renderWork(); renderState();
  const done = r.state.phase === "done";
  for (const id of ["reply", "send", "hint", "confused"]) $(id).disabled = done;
  $("reply").placeholder = r.state.expect === "number" ? "Type the number you get"
    : r.state.phase === "transfer" ? "Type your final answer, e.g. x = 5"
    : "Type your corrected line, e.g. 3x + 6 = 18";
  if (!done) $("reply").focus();
}

function addMsg(m) {
  const d = document.createElement("div");
  d.className = `msg ${m.role}`;
  const tag = m.level && LEVEL_NAMES[m.level] ? `<div class="lvl">${LEVEL_NAMES[m.level]}</div>`
    : m.level === "TRANSFER" ? `<div class="lvl">New problem</div>` : "";
  d.innerHTML = tag + `<div>${rich(m.text)}</div>`;
  $("chat").appendChild(d);
  $("chat").scrollTop = $("chat").scrollHeight;
}

function renderWork() {
  const bad = S.state.bad_line ?? S.origBad;   // keep pointing at the original mistake
  const fixed = S.state.bad_line === null && S.origBad !== null && S.accepted.length > 0;
  renderPhoto($("photo-tutor"), fixed ? null : bad);
  const ol = $("work-lines"); ol.innerHTML = "";
  const q = document.createElement("li"); q.className = "q";
  q.innerHTML = `<span>Q</span><code class="m">${esc(S.question)}</code>`; ol.appendChild(q);
  S.lines.forEach((l, i) => {
    const li = document.createElement("li");
    let cls = bad === null || bad === undefined ? "ok" : i < bad ? "ok" : i === bad ? "bad" : "later";
    if (fixed && i >= bad) cls = i === bad ? "fixed" : "later";
    li.className = cls;
    const icon = { ok: "✓", bad: "✗", fixed: "✗", later: "·" }[cls];
    li.innerHTML = `<span>${icon}</span><code class="m">${esc(l)}</code>`;
    ol.appendChild(li);
  });
  if (S.accepted.length) {
    const h = document.createElement("li"); h.className = "sub"; h.textContent = "Your corrected working";
    ol.appendChild(h);
    S.accepted.forEach((l) => {
      const li = document.createElement("li"); li.className = "ok new";
      li.innerHTML = `<span>✓</span><code class="m">${esc(l)}</code>`; ol.appendChild(li);
    });
  }
}

function renderState() {
  const s = S.state;
  $("s-mis").textContent = s.misconception && s.misconception !== "NONE" ? s.misconception_title : "None";
  $("s-phase").textContent = PHASES[s.phase] || s.phase;
  $("s-mode").textContent = s.mode === "scaffold" ? "Step by step (confused)" : "Normal";
  $("s-mode").className = s.mode === "scaffold" ? "pill amber" : "pill";
  $("s-hints").textContent = s.hints_used;
  $("s-wrong").textContent = s.wrong_replies;
  $("s-reason").textContent = s.reason || "-";
  const ol = $("s-ladder"); ol.innerHTML = "";
  (s.ladder || []).forEach((l, i) => {
    const li = document.createElement("li");
    li.textContent = LEVEL_NAMES[l] || l;
    li.className = i < s.ladder_pos ? "past" : i === s.ladder_pos && s.phase === "fix" ? "now" : "";
    ol.appendChild(li);
  });
}

async function send(kind, content = "") {
  if (!S.sessionId) return;
  if (content) addMsg({ role: "student", text: content });
  else addMsg({ role: "student", text: kind === "hint" ? "💡 Hint please" : "😕 I'm confused" });
  try {
    const r = await api("/api/respond", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: S.sessionId, kind, content, lang: S.lang }) });
    handleTurn(r);
  } catch (e) { addMsg({ role: "tutor", text: e.message }); }
}
function sendReply() {
  const v = $("reply").value.trim();
  if (!v) return;
  $("reply").value = "";
  const isMath = v.includes("=") || S.state.expect === "number" || /^[-\d\s./]+$/.test(v);
  send(isMath ? "line" : "text", v);
}
$("send").addEventListener("click", sendReply);
$("reply").addEventListener("keydown", (e) => e.key === "Enter" && sendReply());
$("hint").addEventListener("click", () => send("hint"));
$("confused").addEventListener("click", () => send("confused"));
$("restart").addEventListener("click", reset);
$("keypad").addEventListener("click", (e) => {
  if (e.target.tagName !== "BUTTON") return;
  const map = { "or": " or ", "√": "√(" };
  const t = map[e.target.textContent] || e.target.textContent;
  const r = $("reply"); const p = r.selectionStart ?? r.value.length;
  r.value = r.value.slice(0, p) + t + r.value.slice(p);
  r.focus(); r.selectionStart = r.selectionEnd = p + t.length;
});

function reset() {
  S.sessionId = null; S.imageUrl = null; S.boxes = [];
  $("file").value = ""; status($("upload-status"), "");
  show("upload");
}

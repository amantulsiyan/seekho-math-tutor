"""The Telegram bot's conversation, without Telegram.

`BotCore` turns chat events (a photo, a text, a button press) into replies (text,
a photo with the ring, an audio clip, buttons). It is a thin client of the MathMind
API, so the bot gets exactly what the web app gets: SymPy checking, the hint ladder,
the leak guard, translation and read-aloud. `telegram_app.py` only moves these
replies to and from Telegram, which keeps this part testable against the real API.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

import httpx

from .ring import draw_ring

LANGS = ("en", "hi", "hinglish")
LANG_NAMES = {"en": "English", "hi": "हिन्दी", "hinglish": "Hinglish"}

S = {
    "en": {
        "welcome": "Hi! I'm MathMind. Send me a photo of a maths question and your working. "
                   "I'll find the one line where it went wrong and help you fix it yourself, "
                   "without giving away the answer.\n\nNo photo? Type the question on the first line "
                   "and your working below it, one step per line.",
        "help": "Send a photo of your working, or type the question and your lines, one per line.\n\n"
                "/new start again   /lang change language",
        "reading": "Reading your handwriting…",
        "confirm_title": "Is this what you wrote?",
        "confirm_body": "Fix anything I misread, but leave your maths as it is. That's what we'll work on.",
        "question": "Question", "check_this": "please check",
        "yes": "Yes, check it", "edit": "Fix a line",
        "edit_how": "Send your working again as text: the question on the first line, then one step per line. "
                    "For more than one question, leave an empty line between them. Here is what I read:",
        "nothing": "I couldn't find any working in that photo. Try a clearer photo, or type it instead.",
        "hint": "Hint", "confused": "I'm confused", "say": "Read aloud",
        "look": "Look at the line circled in red.",
        "done": "All done. Send another photo whenever you want to practise again.",
        "expired": "That session has ended. Send a photo to start again.",
        "new": "Fresh start. Send a photo of your working.",
        "lang_pick": "Choose a language:", "lang_set": "I'll talk in English now.",
        "no_voice": "Read-aloud isn't available for this language right now.",
        "server": "I can't reach the MathMind server right now. Please try again in a minute.",
    },
    "hi": {
        "welcome": "नमस्ते! मैं MathMind हूँ। गणित के सवाल और अपने हल की फ़ोटो भेजिए। मैं वह एक लाइन "
                   "ढूँढूँगा जहाँ गलती हुई, और उत्तर बताए बिना आपको खुद ठीक करने में मदद करूँगा।\n\n"
                   "फ़ोटो नहीं है? पहली लाइन में सवाल और उसके नीचे अपना हल लिखिए, हर लाइन में एक स्टेप।",
        "help": "अपने हल की फ़ोटो भेजिए, या सवाल और अपनी लाइनें टाइप कीजिए, हर लाइन में एक।\n\n"
                "/new फिर से शुरू   /lang भाषा बदलें",
        "reading": "आपकी लिखावट पढ़ रहा हूँ…",
        "confirm_title": "क्या आपने यही लिखा था?",
        "confirm_body": "जो मैंने गलत पढ़ा हो उसे ठीक कीजिए, पर अपना गणित वैसा ही रहने दीजिए। उसी पर हम काम करेंगे।",
        "question": "सवाल", "check_this": "देख लीजिए",
        "yes": "हाँ, जाँचें", "edit": "लाइन ठीक करें",
        "edit_how": "अपना हल फिर से टाइप करके भेजिए: पहली लाइन में सवाल, फिर हर लाइन में एक स्टेप। "
                    "एक से ज़्यादा सवाल हों तो बीच में एक खाली लाइन छोड़िए। मैंने यह पढ़ा था:",
        "nothing": "इस फ़ोटो में मुझे कोई हल नहीं मिला। साफ़ फ़ोटो भेजिए, या टाइप कीजिए।",
        "hint": "संकेत", "confused": "समझ नहीं आया", "say": "पढ़कर सुनाएँ",
        "look": "लाल घेरे वाली लाइन देखिए।",
        "done": "हो गया! जब भी अभ्यास करना हो, नई फ़ोटो भेजिए।",
        "expired": "यह सत्र खत्म हो गया। फिर से शुरू करने के लिए फ़ोटो भेजिए।",
        "new": "नई शुरुआत। अपने हल की फ़ोटो भेजिए।",
        "lang_pick": "भाषा चुनिए:", "lang_set": "अब मैं हिन्दी में बात करूँगा।",
        "no_voice": "इस भाषा में अभी पढ़कर सुनाना उपलब्ध नहीं है।",
        "server": "अभी MathMind सर्वर से जुड़ नहीं पा रहा। थोड़ी देर में फिर कोशिश कीजिए।",
    },
    "hinglish": {
        "welcome": "Hi! Main MathMind hoon. Maths question aur apne kaam ki photo bhejo. Main woh ek line "
                   "dhoondhunga jahan galti hui, aur answer bataye bina tumhe khud theek karne mein help karunga.\n\n"
                   "Photo nahi hai? Pehli line mein question, uske neeche apna kaam likho, har line mein ek step.",
        "help": "Apne kaam ki photo bhejo, ya question aur apni lines type karo, har line mein ek.\n\n"
                "/new phir se shuru   /lang bhasha badlo",
        "reading": "Tumhari handwriting padh raha hoon…",
        "confirm_title": "Kya tumne yahi likha tha?",
        "confirm_body": "Jo maine galat padha ho use theek karo, par apna maths waisa hi rehne do. Usi par kaam karenge.",
        "question": "Question", "check_this": "check karo",
        "yes": "Haan, check karo", "edit": "Line theek karo",
        "edit_how": "Apna kaam phir se type karke bhejo: pehli line mein question, phir har line mein ek step. "
                    "Ek se zyada questions hon to beech mein ek khaali line chhodo. Maine yeh padha tha:",
        "nothing": "Is photo mein mujhe koi kaam nahi mila. Saaf photo bhejo, ya type karo.",
        "hint": "Hint do", "confused": "Samajh nahi aaya", "say": "Padh ke sunao",
        "look": "Laal gol ghere wali line dekho.",
        "done": "Ho gaya! Jab bhi practice karni ho, nayi photo bhejo.",
        "expired": "Yeh session khatam ho gaya. Phir se shuru karne ke liye photo bhejo.",
        "new": "Nayi shuruaat. Apne kaam ki photo bhejo.",
        "lang_pick": "Bhasha chuno:", "lang_set": "Ab main Hinglish mein baat karunga.",
        "no_voice": "Is bhasha mein abhi padh ke sunana available nahi hai.",
        "server": "Abhi MathMind server se connect nahi ho pa raha. Thodi der mein phir try karo.",
    },
}


@dataclass
class Out:
    """One reply. `text` is Telegram HTML. Buttons are rows of (label, callback data)."""
    text: str | None = None
    photo: bytes | None = None
    audio: bytes | None = None
    buttons: list[list[tuple[str, str]]] = field(default_factory=list)


@dataclass
class Chat:
    lang: str = "en"
    photo: bytes | None = None
    problems: list[dict] = field(default_factory=list)     # waiting for the student's "yes"
    boxes: list[list] = field(default_factory=list)        # per question: each step's box on the photo
    editing: bool = False
    session: str | None = None
    expect: str | None = None
    ringed: tuple[int, int] | None = None                  # (question, line) already circled
    said: dict[str, str] = field(default_factory=dict)     # read-aloud id -> text
    said_n: int = 0


class ApiError(Exception):
    pass


def esc(text: str) -> str:
    """Escape for Telegram HTML (quotes can stay as they are)."""
    return html.escape(text, quote=False)


def to_html(text: str) -> str:
    """Tutor text -> Telegram HTML: maths in backticks becomes <code>, the rest is escaped."""
    parts = re.split(r"`([^`]+)`", text.replace("**", ""))
    return "".join(f"<code>{esc(p)}</code>" if i % 2 else esc(p) for i, p in enumerate(parts))


def is_maths(text: str, expect: str | None) -> bool:
    """Same rule as the web app: a maths line goes to the checker, anything else is chat."""
    return "=" in text or expect == "number" or bool(re.fullmatch(r"[-\d\s./]+", text))


def parse_typed(text: str) -> list[dict]:
    """Typed working -> questions: blocks split by empty lines; first line of a block is the question."""
    problems = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        lines = [re.sub(r"^(\d+[.)]|[-*•])\s+", "", l) for l in lines]      # drop list numbering
        if len(lines) >= 2:
            problems.append({"question": re.sub(r"^(q(uestion)?\s*[:.]?\s*)", "", lines[0], flags=re.I),
                             "steps": lines[1:]})
    return problems


class BotCore:
    def __init__(self, client: httpx.AsyncClient):
        self.api = client
        self.chats: dict[int, Chat] = {}

    def chat(self, chat_id: int) -> Chat:
        return self.chats.setdefault(chat_id, Chat())

    def t(self, c: Chat, key: str) -> str:
        return S.get(c.lang, S["en"]).get(key) or S["en"][key]

    # ---------- API ----------

    async def _call(self, method: str, path: str, **kw):
        try:
            r = await self.api.request(method, path, **kw)
        except httpx.HTTPError as exc:
            raise ApiError("server") from exc
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = None
            raise ApiError(detail if isinstance(detail, str) else f"Error {r.status_code}")
        return r

    def _error(self, c: Chat, exc: ApiError) -> list[Out]:
        msg = str(exc)
        return [Out(esc(self.t(c, "server") if msg == "server" else msg))]

    # ---------- events ----------

    async def on_start(self, chat_id: int) -> list[Out]:
        c = self.chat(chat_id)
        return [Out(esc(self.t(c, "welcome")), buttons=[self._lang_row()])]

    async def on_help(self, chat_id: int) -> list[Out]:
        return [Out(esc(self.t(self.chat(chat_id), "help")))]

    async def on_new(self, chat_id: int) -> list[Out]:
        lang = self.chat(chat_id).lang
        self.chats[chat_id] = Chat(lang=lang)
        return [Out(esc(self.t(self.chats[chat_id], "new")))]

    async def on_lang(self, chat_id: int) -> list[Out]:
        return [Out(esc(self.t(self.chat(chat_id), "lang_pick")), buttons=[self._lang_row()])]

    async def on_photo(self, chat_id: int, photo: bytes) -> list[Out]:
        c = self.chat(chat_id)
        lang = c.lang
        self.chats[chat_id] = c = Chat(lang=lang, photo=photo)
        try:
            r = await self._call("POST", "/api/analyze", files=[("photos", ("photo.jpg", photo, "image/jpeg"))])
        except ApiError as exc:
            return self._error(c, exc)
        problems = [p for p in r.json().get("problems", []) if p.get("steps")]
        if not problems:
            return [Out(esc(self.t(c, "nothing")))]
        c.problems = [{"question": p["question"]["text"], "steps": [s["text"] for s in p["steps"]]} for p in problems]
        c.boxes = [[s.get("box") for s in p["steps"]] for p in problems]
        flags = [[bool(s.get("needs_confirm")) for s in p["steps"]] for p in problems]
        return [self._confirm(c, flags)]

    async def on_text(self, chat_id: int, text: str) -> list[Out]:
        c = self.chat(chat_id)
        text = text.strip()
        if c.editing:
            problems = parse_typed(text)
            if not problems:
                return [Out(esc(self.t(c, "edit_how")))]
            c.editing = False
            if [len(p["steps"]) for p in problems] != [len(b) for b in c.boxes]:
                c.boxes = []                       # lines no longer match the photo: no ring
            c.problems = problems
            return [self._confirm(c)]
        if c.session:
            return await self._respond(c, "line" if is_maths(text, c.expect) else "text", text)
        problems = parse_typed(text)
        if problems:
            self.chats[chat_id] = c = Chat(lang=c.lang, problems=problems)
            return [self._confirm(c)]
        return [Out(esc(self.t(c, "help")))]

    async def on_button(self, chat_id: int, data: str) -> list[Out]:
        c = self.chat(chat_id)
        if data.startswith("lang:") and data[5:] in LANGS:
            c.lang = data[5:]
            return [Out(esc(self.t(c, "lang_set")))]
        if data == "go" and c.problems:
            return await self._start(c)
        if data == "edit" and c.problems:
            c.editing = True
            typed = "\n\n".join("\n".join([p["question"], *p["steps"]]) for p in c.problems)
            return [Out(f"{esc(self.t(c, 'edit_how'))}\n\n<pre>{esc(typed)}</pre>")]
        if data in ("hint", "confused"):
            if not c.session:
                return [Out(esc(self.t(c, "expired")))]
            return await self._respond(c, data, "")
        if data.startswith("say:"):
            return await self._say(c, data[4:])
        return [Out(esc(self.t(c, "expired")))]

    # ---------- steps ----------

    def _lang_row(self) -> list[tuple[str, str]]:
        return [(name, f"lang:{code}") for code, name in LANG_NAMES.items()]

    def _confirm(self, c: Chat, flags: list[list[bool]] | None = None) -> Out:
        multi = len(c.problems) > 1
        parts = [f"<b>{esc(self.t(c, 'confirm_title'))}</b>"]
        for qi, p in enumerate(c.problems):
            head = f"{self.t(c, 'question')} {qi + 1}" if multi else self.t(c, "question")
            parts.append(f"\n<b>{esc(head)}:</b> {esc(p['question'])}")
            for li, step in enumerate(p["steps"]):
                flag = flags and qi < len(flags) and li < len(flags[qi]) and flags[qi][li]
                mark = f"  <i>({esc(self.t(c, 'check_this'))})</i>" if flag else ""
                parts.append(f"{li + 1}. <code>{esc(step)}</code>{mark}")
        parts.append(f"\n{esc(self.t(c, 'confirm_body'))}")
        return Out("\n".join(parts), buttons=[[(self.t(c, "yes"), "go"), (self.t(c, "edit"), "edit")]])

    async def _start(self, c: Chat) -> list[Out]:
        try:
            if len(c.problems) == 1:
                p = c.problems[0]
                r = await self._call("POST", "/api/start", json={**p, "lang": c.lang})
            else:
                r = await self._call("POST", "/api/start_page", json={"problems": c.problems, "lang": c.lang})
        except ApiError as exc:
            return self._error(c, exc)
        turn = r.json()
        c.session = turn["session_id"]
        return await self._render(c, turn)

    async def _respond(self, c: Chat, kind: str, content: str) -> list[Out]:
        try:
            r = await self._call("POST", "/api/respond", json={"session_id": c.session, "kind": kind,
                                                                "content": content, "lang": c.lang})
        except ApiError as exc:
            if "expired" in str(exc).lower():
                c.session = None
                return [Out(esc(self.t(c, "expired")))]
            return self._error(c, exc)
        return await self._render(c, r.json())

    async def _render(self, c: Chat, turn: dict) -> list[Out]:
        state = turn.get("state", {})
        c.expect = state.get("expect")
        tutor = [m["text"] for m in turn.get("messages", []) if m.get("role", "tutor") == "tutor" and m.get("text")]
        out: list[Out] = []

        ring = self._ring(c, turn)
        if ring is not None:
            out.append(Out(esc(self.t(c, "look")), photo=ring))

        if tutor:
            out.append(Out("\n\n".join(to_html(t) for t in tutor)))
        done = state.get("phase") == "done"
        if done:
            out.append(Out(esc(self.t(c, "done"))))
            c.session = None
        elif out:
            rows = [[(self.t(c, "hint"), "hint"), (self.t(c, "confused"), "confused")]]
            if tutor and await self._voice_ok(c):
                rows.append([(self.t(c, "say"), f"say:{self._remember(c, ' '.join(tutor))}")])
            out[-1].buttons = rows
        return out

    def _ring(self, c: Chat, turn: dict) -> bytes | None:
        """The photo with the wrong line circled, if there's a new line to circle."""
        if not c.photo or not c.boxes:
            return None
        state = turn.get("state", {})
        line = next((m["highlight"] for m in reversed(turn.get("messages", []))
                     if m.get("highlight") is not None), None)
        if line is None and state.get("phase") == "fix":
            line = state.get("bad_line")
        q = (state.get("problem") or 1) - 1
        if line is None or not (0 <= q < len(c.boxes)):
            return None
        boxes = c.boxes[q]
        if len(boxes) != len(turn.get("lines", boxes)) or not (0 <= line < len(boxes)) or not boxes[line]:
            return None                            # the lines changed since the photo: don't guess
        if c.ringed == (q, line):
            return None                            # already showed this one
        c.ringed = (q, line)
        try:
            return draw_ring(c.photo, boxes[line])
        except Exception:
            return None                            # a ring is a nice extra, never a reason to fail

    def _remember(self, c: Chat, text: str) -> str:
        c.said_n += 1
        key = str(c.said_n)
        c.said[key] = text
        while len(c.said) > 30:
            c.said.pop(next(iter(c.said)))
        return key

    async def _voice_ok(self, c: Chat) -> bool:
        try:
            cfg = (await self._call("GET", "/api/config")).json()
        except ApiError:
            return False
        return c.lang in cfg.get("tts_langs", [])

    async def _say(self, c: Chat, key: str) -> list[Out]:
        text = c.said.get(key)
        if not text:
            return [Out(esc(self.t(c, "expired")))]
        try:
            url = (await self._call("POST", "/api/tts", json={"text": text[:2000], "lang": c.lang})).json()["url"]
            audio = (await self._call("GET", url)).content
        except ApiError:
            return [Out(esc(self.t(c, "no_voice")))]
        return [Out(audio=audio)]

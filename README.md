# MathMind: find the line where your thinking broke

## The problem

A Class 10 student gets a maths question wrong. Most AI tools ignore what the student wrote and print a perfect
solution, which the student copies and forgets. What the student actually needs is what a good teacher does:
point at **the one line in their notebook where their thinking broke**, and help them fix it themselves.

The task (Seekho AI Intern, Stage 1): a student uploads a photo of a maths question and their handwritten
attempt. Build an AI that

- reads the handwritten attempt,
- finds the step where it went wrong,
- guides the student to fix it **without giving away the answer**,
- and handles two kinds of student: one who gets it quickly, and one who stays confused.

Seekho teaches in Indian languages, so MathMind also tutors in **English, हिन्दी and Hinglish**.

---

## Architecture

```mermaid
flowchart LR
    S([Student]) --> W[Web app<br/>React + Vite]
    S --> T[Telegram bot]
    W -->|/api/analyze · /api/start · /api/respond| API
    T -->|same API| API

    subgraph API[FastAPI server]
        direction TB
        E[Extractor<br/>exact transcription] --> L[Line finder<br/>ink bands from pixels]
        E --> C{{Student confirms lines}}
        C --> V[Verifier<br/>SymPy solution sets]
        V -->|first wrong line| D[Diagnoser<br/>mal-rule library]
        D -->|misconception + correct step| TU[Tutor<br/>hint ladder + state machine]
        C -.word problems.-> WP[LLM tutor<br/>SymPy cross-checks equations]
        WP --> TU
        TU --> G[Leak guard] --> I18N[Translator<br/>maths protected] --> G2[Leak guard again]
        G2 --> TTS[Read-aloud]
    end

    E -.-> OAI[(OpenAI vision/text<br/>Groq optional)]
    I18N -.-> OAI
    TTS -.-> DG[(Deepgram TTS)]
    E --> CA[(cache/)]
    TU --> TR[(traces/)]
```

Eraser diagram: _image to be added_ (source: [docs/architecture.eraser](docs/architecture.eraser))

**The rule behind it: code decides, the AI only reads and talks.** An LLM reads the handwriting and does the
talking. Everything that has to be *right* is done in code with SymPy: whether a step is wrong, which line,
which misconception, whether a reply fixes it, and whether a hint leaks the answer.

---

## Screenshots

Using the built-in **Sign mistake** sample: the student wrote `5x - 2x = 9 - 3`, but moving `-3` across should make it `+3`.

| 1. Upload a photo of your working | 2. Check the lines were read right |
|---|---|
| ![Upload screen with a photo dropzone and three sample problems](docs/screenshots/upload.png) | ![Confirm screen: the photo beside the transcribed lines, each editable](docs/screenshots/confirm.png) |

**3. MathMind circles the first wrong line on the photo and coaches the student to fix it, without giving the answer.**

![Tutor screen: the wrong line circled in red on the photo, and the tutor's first hint](docs/screenshots/tutor.png)

Dark mode, and the same flow on a phone:

<p align="center">
  <img src="docs/screenshots/dark-tutor.png" alt="Tutor screen in dark mode" width="56%">
  <img src="docs/screenshots/mobile-upload.png" alt="Upload screen on a phone" width="20%">
  <img src="docs/screenshots/mobile-tutor.png" alt="Tutor screen on a phone, with the wrong line circled" width="20%">
</p>

---

## Links

- **Hosted website:** _link to be added_
- **Demo video (Google Drive, under 5 min):** _link to be added_
- **Telegram bot:** [@seekho_math_bot](https://t.me/seekho_math_bot) (send it a photo of your working)

---

## How we solved the problems we hit

**1. The AI "fixed" the student's mistake while reading it.** Vision models correct maths as they transcribe. If
a student wrote `3x + 2 = 18` and the model reads `3x + 6 = 18`, the mistake is gone. The prompt insists on an
exact copy ("if a line is wrong, copy it wrong") at temperature 0, and the student always confirms the lines
before anything is checked. The model reported confidence 1.0 on every line, so its confidence is never trusted
on its own.

**2. An LLM grading maths is sometimes confidently wrong.** A tutor that wrongly says "this line is wrong" does
more harm than no tutor. So SymPy grades: a step is valid when it keeps the **same set of solutions** as the line
before. This works even when students skip steps or write things differently, and comparing the sets also gives
the *kind* of error: a smaller set is a lost root (`x² = 9 → x = 3`), a bigger one an extra root.

**3. SymPy hid the very mistake we were looking for.** It turns `3(x+2)` into `3x + 6` the moment it reads it. Lines
are parsed with `evaluate=False`, so the student's own form survives.

**4. Saying *why* a line is wrong, not just *that* it is.** We use the "buggy rules" idea from tutoring research:
students' mistakes are mostly *systematic* wrong rules. Each rule is applied to the line before the mistake; if
one output has the same solutions as what the student wrote, that is the diagnosis, with the exact spot and the
correct step. A mistake no rule explains is reported as "unrecognised" and gets general hints, never a guess.

| Rule | Student writes |
|---|---|
| Bracket only partly multiplied | `3(x+2)` → `3x + 2` |
| Minus not given to every term | `-(x+2)` → `-x + 2` |
| Sign not changed when moving a term | `2x + 5 = 11` → `2x = 11 + 5` |
| Wrong operation to undo | `3x = 12` → `x = 12 - 3` |
| Added unlike terms | `2x + 3` → `5x` |
| Squared each term separately | `(x+3)²` → `x² + 9` |
| Wrong sign of root from a factor | `(x-2)(x-3) = 0` → `x = -2, -3` |
| A solution was lost | `x² = 9` → `x = 3` |
| Calculation slip | `3x = 9 + 3` → `3x = 13` |

**5. The red ring landed on the wrong line.** We first asked the model where each line was, but its coordinates were
off by a different scale in x and y. Now the positions come from the pixels: ink is anything much darker than its
surroundings (this ignores shadows and notebook ruling, and adapts to dim photos), each band of ink is a written
line, and the student's N lines are the last N bands. It takes about 0.04 s. If the bands don't match the
transcription, no ring is drawn on the photo; the wrong line is circled in the typed list instead.

**6. WhatsApp photos arrived sideways.** WhatsApp strips the rotation tag, so the browser shows the photo sideways
and the lines run down the page. The line finder then looks for bands in the columns, and works out which end the
lines start from by the margin, where handwriting lines up.

**7. Teaching instead of telling.** A hint ladder gives a little more each time, almost all computed in code:

| Level | What the student sees |
|---|---|
| L0 Point at the line | "Your working is going well until line 1: `3x + 2 = 18`…" |
| L1 Contradiction | The student's **own answer** put into the line before shows the two sides don't match, without revealing the right answer |
| L2 The idea | A question about the missing concept ("the number outside the bracket multiplies which terms?") |
| L3 Similar example | Worked example with different numbers and **y** instead of x, so it can't be copied |
| L4 Fill the blank | `3x + __ = 18`: the blank is exactly where their line differs from the correct one |
| L5 Corrected step | Only the corrected step, **never the final answer** |

**8. Two students, one system.** These are not two scripts; both come out of the same state machine.
- **Quick:** fixes the line after a hint or two, finishes the answer, then gets **one new problem with the same
  trap** to check it stuck.
- **Confused:** two wrong tries at the same hint, the "I'm confused" button, or a confused-sounding message (the
  LLM classifies it, with an English/Hinglish keyword fallback) switches to **step-by-step mode**: a small
  calculation, a worked example, an easier practice problem with the same trap, then back to their own line.

The **"Tutor's thinking"** panel shows the mode, the hint ladder and the reason for every decision.

**9. The answer must never leak.** Every message passes a leak guard before it is shown. It finds anything that
states the unknown's value (`x = 4`, `x is 4`, `x = 12/3`, Hindi digits), works it out, and blocks the message if it
is the final answer. A test runs the whole ladder for every misconception, on both paths, and checks nothing leaks.

**10. Translation must not change the maths.** Hints are written in English and translated by the LLM, but every
equation and number is swapped for a placeholder (`⟦0⟧`) first. If a placeholder is missing, repeated or
invented, or the result fails the leak guard (which runs again after translation), the English is shown instead.

**11. Beyond equations.** Word problems go to an LLM tutor that finds the wrong line, while SymPy cross-checks
every equation step it can. A page with several questions is split per question, and each is tutored in turn.

### Honest limitations
- Handwriting: real messy handwriting is misread more often, which is why the confirm step is never skipped.
- Diagnosis is only as good as the rule library: mistakes outside it get general hints, not a named misconception.
- Translation is done by an LLM, so wording can be a little stiff.
- LLM errors never break the tutor: it falls back to English and keyword matching, and logs the error to the trace.
- Sessions live in memory: restarting the server ends them. Results for the same photo are cached by image hash.

---

## Setup

Needs Python 3.11+, Node 18+, and an [OpenAI](https://platform.openai.com) API key. The key is used to read
handwriting, tutor word problems, translate and understand free-text replies; equation steps are checked locally
by SymPy. Groq also works: set `LLM_PROVIDER=groq` and `GROQ_API_KEY` in `.env`.

Read-aloud (optional): add `DEEPGRAM_API_KEY` to `.env` and a speaker button appears on every tutor message.
Deepgram reads English and Hinglish; Hindi is read by OpenAI.

```bash
git clone https://github.com/amantulsiyan/seekho-math-tutor.git
cd seekho-math-tutor
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # Windows: copy .env.example .env
# open .env and put your key after OPENAI_API_KEY=
cd frontend && npm install && npm run build && cd ..   # builds the React app into frontend/dist
uvicorn app.main:app --port 8000
```

Open http://localhost:8000. No photo handy? Click a sample on the first screen, or use **"Or type it instead"**,
which works for equations even without an API key.

Front-end development: run the API with `--reload`, then `cd frontend && npm run dev` and open
http://localhost:5173 (it proxies `/api` to port 8000).

### Telegram bot

Send the bot a photo of your working, confirm the lines, and it sends the photo back with the wrong line circled
in red, then coaches the fix in the chat. It has Hint, I'm confused and Read aloud buttons, `/lang` for English,
Hindi or Hinglish, and also accepts typed working (question on the first line, one step per line).

1. In Telegram, message [@BotFather](https://t.me/BotFather), send `/newbot`, and copy the token.
2. Put it in `.env` as `TELEGRAM_BOT_TOKEN=...`.
3. With the server running, start the bot in a second terminal: `python -m app.bot`

The bot is a thin client of the same API (`MATHMIND_API_URL`, default `http://localhost:8000`), so it gets exactly
what the web app gets. Run this way, it uses long polling, so it needs no public URL.

**Hosted (webhook mode).** On a host such as Render there is no separate always-on process, so the bot runs
inside the web server instead. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_URL` (the server's public address,
e.g. `https://mathmind.onrender.com`). On startup the server registers `{TELEGRAM_WEBHOOK_URL}/telegram/webhook`
with Telegram and handles updates there; each request must carry a secret token (`TELEGRAM_WEBHOOK_SECRET`, or
one derived from the bot token), so no one else can send the bot updates. Don't run `python -m app.bot` at the
same time: starting polling removes the webhook.

### Tests

151 tests, no API key or network needed (the LLM is faked):

```bash
pytest
```

They cover line finding on the photo (upright and sideways), parser and verifier edge cases, every misconception,
the extractor with a fake model, the quick and the confused student driven through the tutor, the leak guard on the
full ladder, translation safety, the Telegram bot's conversation, and every API route.

Try the photo pipeline from the command line:

```bash
python scripts/try_pipeline.py samples/synthetic_dist_error.jpg --no-cache
```

---

## Project structure

```
app/
  main.py          FastAPI routes: analyze, start, start_page, respond, session, tts
  extractor.py     photo → exact transcription of each line (vision LLM)
  lines.py         finds each written line on the photo from the pixels (upright or sideways)
  parser.py        text → SymPy without simplifying; fmt() prints maths the way students write it
  verifier.py      solution-set check of every step → first wrong line
  malrules.py      library of common wrong rules (each gives the wrong line + the correct step)
  diagnoser.py     which rule explains the wrong step
  hints.py         content of every hint level, computed in code
  leakguard.py     blocks any message that gives away the answer
  i18n.py          Hindi / Hinglish translation with the maths protected
  tutor.py         adaptive state machine (fix → finish → transfer → done)
  llm_tutor.py     word problems: the model finds the line, SymPy cross-checks every equation step
  llm/             provider interface + OpenAI (default) and Groq implementations
  tts.py           read-aloud: maths spelled out, streamed from Deepgram (OpenAI for Hindi)
  bot/             Telegram bot: core.py (conversation), ring.py (red ring on the photo), telegram_app.py
frontend/          React + TypeScript (Vite)
tests/             pytest suite
samples/           sample images for the demo
scripts/           command-line pipeline runner
docs/              screenshots and the architecture diagram source
```

## Credits

Built on open-source libraries:
[SymPy](https://www.sympy.org) (all maths checking),
[FastAPI](https://fastapi.tiangolo.com) and [Uvicorn](https://www.uvicorn.org) (web server),
[Pillow](https://python-pillow.org) (image handling),
[OpenAI](https://github.com/openai/openai-python) and [Groq](https://github.com/groq/groq-python) Python SDKs (LLM calls),
[python-telegram-bot](https://python-telegram-bot.org) (Telegram bot),
[React](https://react.dev), [Vite](https://vitejs.dev) and [Lucide](https://lucide.dev) (front end),
[python-dotenv](https://github.com/theskumar/python-dotenv),
[pytest](https://pytest.org) and [HTTPX](https://www.python-httpx.org) (tests).
Read-aloud by [Deepgram](https://deepgram.com) Aura. The sample images were generated with the Windows "Ink Free" font.

The "mal-rule" approach to diagnosing student errors comes from research on intelligent tutoring systems, for
example Brown & Burton's work on systematic "bugs" in procedural skills (1978) and Sleeman's mal-rules for algebra
(1984). All code in this repository was written for this assignment, with the help of AI coding tools (allowed by
the brief).

# MathMind: find the line where your thinking broke

A web prototype for school students. You upload a photo of a maths question and your handwritten attempt.
MathMind finds **the first line where your working went wrong**, works out **which misconception caused it**,
and walks you to the fix with hints that **never give away the final answer**, in **English, हिन्दी or Hinglish**.

**Demo video (under 5 min):** _link to be added_

## Screenshots

Using the built-in **Sign mistake** sample: the student wrote `5x - 2x = 9 - 3`, but moving `-3` across should make it `+3`.

| 1. Upload a photo of your working | 2. Check the lines were read right |
|---|---|
| ![Upload screen: "Show me your solution", with a photo dropzone styled as an exercise-book page and three sample problems](docs/screenshots/upload.png) | ![Confirm screen: the photo beside the transcribed lines, each editable, before checking](docs/screenshots/confirm.png) |

**3. MathMind circles the first wrong line on your photo and coaches you to fix it, without giving the answer.**

![Tutor screen: the wrong line circled in red on the photo with a "Check this line" note, and the tutor's first hint](docs/screenshots/tutor.png)

Dark mode, and the same flow on a phone:

<p align="center">
  <img src="docs/screenshots/dark-tutor.png" alt="Tutor screen in dark mode" width="56%">
  <img src="docs/screenshots/mobile-upload.png" alt="Upload screen on a phone" width="20%">
  <img src="docs/screenshots/mobile-tutor.png" alt="Tutor screen on a phone, with the wrong line circled" width="20%">
</p>

---

## Setup

Needs Python 3.11+, Node 18+, and an [OpenAI](https://platform.openai.com) API key. The key is used to read
handwriting, check word problems and understand free-text replies; equation steps are checked locally by SymPy.
Groq still works: set `LLM_PROVIDER=groq` and `GROQ_API_KEY` in `.env`.

Read-aloud (optional): add `DEEPGRAM_API_KEY` to `.env` and a speaker button appears on every tutor message.
Deepgram's Aura voices (`DEEPGRAM_TTS_MODEL`, default `aura-2-thalia-en`) read English and Hinglish. Deepgram has
no Hindi voice, so Hindi is read by OpenAI when `OPENAI_API_KEY` is set, and is otherwise silent.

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

Front-end development with hot reload: run the API as above, then `cd frontend && npm run dev` and open
http://localhost:5173 (it proxies `/api` to port 8000).

### Telegram bot (optional)

Students can also use MathMind from Telegram: send a photo of the working, confirm the lines, and the
bot sends the photo back with the wrong line circled in red, then coaches the fix in the chat. It has Hint,
I'm confused and Read aloud buttons, `/lang` for English, Hindi or Hinglish, and also accepts typed working
(question on the first line, one step per line).

1. In Telegram, message [@BotFather](https://t.me/BotFather), send `/newbot`, and copy the token it gives you.
2. Put it in `.env` as `TELEGRAM_BOT_TOKEN=...`.
3. With the server running (above), start the bot in a second terminal:

```bash
python -m app.bot
```

The bot is a thin client of the same API (`MATHMIND_API_URL`, default `http://localhost:8000`), so it gets
exactly what the web app gets: SymPy checking, the hint ladder, the answer-leak guard, translation and
read-aloud. It uses long polling, so it needs no public URL.

Run the tests (no API key or network needed, the LLM is faked):

```bash
pytest
```

Try the photo pipeline from the command line:

```bash
python scripts/try_pipeline.py samples/synthetic_dist_error.jpg --no-cache
```

---

## My approach

### The idea in one line
**Code decides, the AI only reads and talks.** An LLM reads the handwriting. Everything that has to be *right* is
done in code with SymPy: whether a step is wrong, which line, which misconception, whether a reply fixes it, and
whether a hint leaks the answer.

Why: if an LLM grades maths, it is sometimes confidently wrong, and a tutor that wrongly says "this line is wrong"
does more harm than no tutor at all. Code gives the same correct verdict every time, and I can test it.

### How it works

```
Photo ─► 1. Extractor     vision LLM copies each line EXACTLY (mistakes included);
            │             the line positions on the photo are found from the pixels
            │
            ▼
         2. Confirm       student checks/edits the transcribed lines (models misread, and can "fix" maths)
            │
            ▼
         3. Verifier      SymPy: does each step keep the same set of solutions? → first wrong line
            │
            ▼
         4. Diagnoser     which common wrong rule turns the line before into the student's line? → misconception
            │
            ▼
         5. Tutor         hint ladder + adaptive state machine; every reply checked by SymPy
            │             ├─ Leak guard: no message may state the final answer
            │             └─ Translation to Hindi/Hinglish, maths protected, leak guard runs again
            ▼
         6. Web UI        red box on the photo · chat · "Tutor's thinking" panel
```

**1. Reading the photo, without "fixing" it.** Vision models like to correct maths while transcribing it. If a
student wrote `3x + 2 = 18` and the model reads `3x + 6 = 18`, the mistake is gone. The prompt insists on an exact
copy ("if a line is wrong, copy it wrong"), runs at temperature 0, and the student always confirms the lines before
anything is checked.

**Pointing at the line on the photo.** I first asked the model for each line's position, but its coordinates were
measurably off (a different scale in x and y), so the box landed on the wrong line. Now the positions come from
the image itself: pixels much darker than their surroundings are ink (this ignores shadows and the faint ruled
lines of a notebook), each horizontal band of ink is a written line, and the student's N lines are the last N
bands. It takes about 0.04 s. If the bands don't match the transcription, no box is drawn rather than a wrong one.

**2. Finding the wrong line.** Comparing lines as text fails (students skip steps and write things differently).
Instead, a step is valid when it keeps the **same set of solutions** as the line before. Comparing the sets also
tells the *kind* of error: a smaller set means a lost root (`x² = 9 → x = 3`), a bigger one an extra root,
anything else a wrong step. Lines are parsed with `evaluate=False`, because SymPy would otherwise turn `3(x+2)`
into `3x + 6` as soon as it reads it and hide the very mistake we are looking for.

**3. Naming the misconception.** This uses the "buggy rules" idea from research on tutoring systems: students'
mistakes are mostly *systematic* wrong rules. The library has 7 rewrite rules plus 2 checks:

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

Each rule is applied to the line *before* the mistake. If one of its outputs has the same solutions as what the
student wrote, that is the diagnosis: deterministic, with the exact spot (`site`) and the correct version of the
step. A mistake no rule explains is reported as "unrecognised", and the tutor uses only the general hints, rather
than guessing.

**4. Teaching instead of telling: the hint ladder.** Each level gives a little more, and almost all of it is
computed in code:

| Level | What the student sees |
|---|---|
| L0 Point at the line | "Your working is going well until line 1: `3x + 2 = 18`…" |
| L1 Contradiction | "`3x + 2 = 18` is true when x = 16/3. Put x = 16/3 into the line before: the left side is 22, the right side is 18." The student's **own answer** proves the step is wrong, without revealing the right answer. |
| L2 The idea | A question about the missing concept ("the number outside the bracket multiplies which terms?") |
| L3 Similar example | Worked example with different numbers and **y** instead of x, so it can't be copied |
| L4 Fill the blank | `3x + __ = 18`: the blank is exactly where their line differs from the correct one |
| L5 Corrected step | Only the corrected step, **never the final answer**. If the correct step *is* the answer, they get the blank instead |

**5. Two students, one system.** The brief asks for a student who gets it quickly and one who stays confused.
These are not two scripts. They come out of the same rules:

- **Quick:** fixes the line after a hint or two, finishes the answer, then gets **one new problem with the same
  trap** to check it really stuck.
- **Confused:** two wrong tries at the same hint, the "I'm confused" button, or a confused-sounding message
  (classified by the LLM, with an English/Hinglish keyword fallback) switches to **step-by-step mode**. The student
  does a small calculation themselves (puts their answer into the line before), sees a worked example, solves an
  easier practice problem with the same trap, then comes back to their own line.

The **"Tutor's thinking"** panel shows the current mode, the hint ladder and the reason for every decision
("2 wrong tries at the same hint, so I'm switching to step-by-step mode"), so you can see *why* it behaves the way
it does.

**6. In the student's own language.** Seekho teaches in Indian languages, so the tutor speaks English, हिन्दी or
Hinglish (Hindi in Roman letters, the way students text). Hints are written in English and translated by the LLM,
but the translator never sees the maths: every equation and number is swapped for a placeholder (`⟦0⟧`) first.
A translation is thrown away, and the English shown, if a placeholder is missing, repeated or invented (so no
number can be changed or added) or if the result fails the leak guard, which runs again after translation.
Students can also reply in Hinglish ("samajh nahi aaya" is recognised as confused).

**7. The answer never leaks.** Every message passes a leak guard before it is shown. It finds anything that states
the unknown's value (`x = 4`, `x is 4`, `x = 12/3`, Hindi or Kannada digits), works it out, and blocks the message
if it is the final answer. It also blocks the corrected step before L5. A test runs the whole ladder for every
misconception, on both the quick and the confused path, and checks that nothing leaks.

### Scope and honest limitations
- **Covered:** linear equations (including brackets and terms on both sides) and quadratic equations
  (factorisation, `x² = k`). Geometry, trigonometry, word problems and other chapters are **not** supported yet;
  a line with words in it is sent back to the student to fix.
- **Handwriting:** tested so far on generated handwriting-style images; real messy handwriting will be misread
  more often. That is why the confirm step exists and is never skipped. The model reported confidence 1.0 on every
  line, so its self-reported confidence is not trusted on its own.
- **Diagnosis** is only as good as the rule library: mistakes outside it get general hints, not a named misconception.
- **Translation** is done by an LLM: wording can be a little stiff, and labels made in the browser (hint level
  names, status messages) are still in English. Kannada and other languages would only need a new prompt.
- **LLM errors never break the tutor:** it falls back to English and to keyword matching, and records the error
  in the session trace. (That trace is how I found that the first text model I configured didn't exist.)
- **Vision model:** `qwen/qwen3.8-27b` on Groq is a *preview* model. The model name is a setting in `.env`, and all
  LLM calls go through a small interface (`app/llm/base.py`), so another provider is one class away.
- Results for the same photo are cached (by image hash, in `cache/`) so a demo is repeatable.
- Sessions live in memory: restarting the server ends them. Each session is also written to `traces/<id>.jsonl`.

### Testing
95 tests, no network needed (`pytest`):
- line finding on the photo (ignores notebook ruling, refuses to guess on a mismatch),
- translation safety: placeholders kept, a leaking or broken translation falls back to English,
- parser and verifier edge cases (lost root, extra root, `±`, "Solve:" prefixes),
- every misconception detected on the right line,
- extractor retry, caching and validation with a fake model,
- **persona tests**: the quick and the confused student driven through the tutor,
- leak-guard tests, plus the full ladder for every misconception with no answer leaked,
- API tests for every route.

---

## Project structure

```
app/
  main.py          FastAPI routes: /api/analyze, /api/start, /api/respond, /api/session/{id}
  extractor.py     photo → exact transcription of each line (vision LLM)
  lines.py         finds each written line on the photo from the pixels (for the red box)
  parser.py        text → SymPy without simplifying; fmt() prints maths the way students write it
  verifier.py      solution-set check of every step → first wrong line
  malrules.py      library of common wrong rules (each gives the wrong line + the correct step)
  diagnoser.py     which rule explains the wrong step
  hints.py         content of every hint level, computed in code
  leakguard.py     blocks any message that gives away the answer
  i18n.py          Hindi / Hinglish translation with the maths protected
  tutor.py         adaptive state machine (fix → finish → transfer → done)
  llm/             provider interface + OpenAI (default) and Groq implementations
  llm_tutor.py     word problems: the model finds the line, SymPy cross-checks every equation step
  tts.py           read-aloud: maths spelled out, streamed from Deepgram (OpenAI for Hindi)
  bot/             Telegram bot: core.py (the conversation, no Telegram), ring.py (red ring on the photo),
                   telegram_app.py (Telegram wiring; run with python -m app.bot)
frontend/          React + TypeScript (Vite): src/components/ holds each screen and the shared UI pieces
tests/             pytest suite
samples/           sample images for the demo
scripts/           command-line pipeline runner
docs/screenshots/  the screenshots in this README
```

## Credits

Built on open-source libraries:
[SymPy](https://www.sympy.org) (all maths checking),
[FastAPI](https://fastapi.tiangolo.com) and [Uvicorn](https://www.uvicorn.org) (web server),
[Pillow](https://python-pillow.org) (image handling),
[Groq Python SDK](https://github.com/groq/groq-python) (LLM calls),
[python-dotenv](https://github.com/theskumar/python-dotenv),
[pytest](https://pytest.org) and [HTTPX](https://www.python-httpx.org) (tests).
Models via Groq: `qwen/qwen3.8-27b` (vision) and `openai/gpt-oss-120b` (text: translation and reading replies).
The sample images were generated with the Windows "Ink Free" font.

The "mal-rule" (buggy rule) approach to diagnosing student errors comes from research on intelligent tutoring
systems, for example Brown & Burton's work on systematic "bugs" in students' procedural skills (1978) and
Sleeman's mal-rules for algebra (1984). All code in this repository was written for this assignment, with the
help of AI coding tools (allowed by the brief).

"""Run the full read -> verify -> diagnose pipeline on photos from the command line.

Usage:  python scripts/try_pipeline.py samples/photo1.jpg [more photos...] [--no-cache]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from app.diagnoser import diagnose  # noqa: E402
from app.extractor import extract  # noqa: E402
from app.llm.groq_provider import GroqProvider  # noqa: E402
from app.parser import ParseError, parse_line, parse_steps  # noqa: E402
from app.verifier import verify  # noqa: E402


def main():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    images = [Path(a).read_bytes() for a in args]
    ex = extract(images, GroqProvider(), use_cache="--no-cache" not in sys.argv)

    if ex.notes:
        print("NOTES:", ex.notes)
    for w in ex.warnings:
        print("WARNING:", w)

    for n, prob in enumerate(ex.problems, 1):
        print(f"\n===== QUESTION {n}: {prob.question.text}")
        for i, s in enumerate(prob.steps):
            flag = "  <- confirm" if s.needs_confirm else ""
            print(f"  [{i}] {s.text:<28} conf={s.confidence:.2f} box={s.box}{flag}")
        try:
            q, steps = parse_line(prob.question.text), parse_steps([s.text for s in prob.steps])
        except ParseError as exc:
            print("  Cannot check yet, a line needs fixing:", exc)
            continue
        v = verify(q, steps)
        d = diagnose(q, steps, v)
        print("  FIRST WRONG LINE:", v.first_bad, "| final answer correct:", v.final_correct)
        print("  DIAGNOSIS:", json.dumps(d.to_dict(), indent=2))


if __name__ == "__main__":
    main()

"""Solve every loaded paper listed in exams/content/intake_manifest.json, one paper at a time, with the two
solvers (`python -m exams.cli solve ... --only-unanswered`). Papers run one after another, not in parallel: every
solve shares the same Groq and Gemini per-minute limits, so a second paper at once only adds rate-limit retries.

Resumable: an answer is saved per question, and --only-unanswered skips what is already answered, so the loop can be
stopped and started again. Papers not yet loaded are skipped; re-run after load_from_manifest.py loads more.

    PYTHONUNBUFFERED=1 python scripts/solve_from_manifest.py [--only model|pilot|national]
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from db.session import SessionLocal  # noqa: E402
from exams.identity import paper_dirname, paper_key  # noqa: E402
from exams.models import EsslcePaper  # noqa: E402

CONTENT = BACKEND / "exams" / "content"
LOGS = BACKEND / "exams_out" / "_logs"


def unanswered(e: dict) -> int | None:
    """Questions still waiting for the solvers, or None when the paper is not loaded."""
    db = SessionLocal()
    try:
        paper = db.query(EsslcePaper).filter_by(**paper_key(e)).first()
        # a publisher's key, or an AI answer solved while the second model was down, counts as work until both solvers
        # have checked it (cross_check_status is set then)
        return None if paper is None else sum(
            1 for q in paper.questions
            if q.answer_source is None
            or (q.answer_source in ("publisher_key", "ai_derived") and q.cross_check_status is None))
    finally:
        db.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=("national", "pilot", "model"))
    args = ap.parse_args()
    entries = [e for e in json.loads((CONTENT / "intake_manifest.json").read_text(encoding="utf-8"))
               if e["status"] == "load" and (not args.only or e["exam_kind"] == args.only)]
    LOGS.mkdir(parents=True, exist_ok=True)
    for e in entries:
        left = unanswered(e)
        name = paper_dirname(e)
        if not left:
            print(f"skip {name}: " + ("not loaded" if left is None else "every question answered"), flush=True)
            continue
        cmd = [sys.executable, "-m", "exams.cli", "solve", e["subject"], str(e["year_ec"]), "--kind", e["exam_kind"],
               "--only-unanswered"]
        for flag, key in (("--provider", "provider"), ("--form", "form"), ("--stream", "stream"), ("--round", "round")):
            if e.get(key):
                cmd += [flag, str(e[key])]
        with (LOGS / f"{name}.solve.log").open("a", encoding="utf-8") as f:
            code = subprocess.run(cmd, cwd=BACKEND, stdout=f, stderr=subprocess.STDOUT,
                                  env={**os.environ, "PYTHONUNBUFFERED": "1"}).returncode
        print(f"{'solved' if code == 0 else 'FAILED'} {name}: {left} were unanswered, {unanswered(e)} still are",
              flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

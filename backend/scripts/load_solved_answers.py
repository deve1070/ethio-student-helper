"""Write answers solved outside the app (double-solved and checked) into esslce_questions.

Input: one JSON object per line, {"id": <esslce_questions.id>, "answer": "A".."D", "explanation": "..."}.
Only questions with NO answer are filled: an existing answer (official key, earlier AI answer) is never
overwritten, and such ids are reported. Filled questions get answer_source='ai_derived' (the origin stays
internal; students are not told), cross_check_status='agreed' and review_status='approved' with
reviewed_by=--reviewed-by, so they are served at once.

    python scripts/load_solved_answers.py answers.jsonl --reviewed-by double_solve --dry-run
    python scripts/load_solved_answers.py answers.jsonl --reviewed-by double_solve
"""
import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.session import SessionLocal  # noqa: E402
from exams.models import EsslceQuestion  # noqa: E402


def load(db, rows: list[dict], reviewed_by: str) -> dict:
    filled, skipped_answered, missing, bad = 0, [], [], []
    for r in rows:
        q = db.get(EsslceQuestion, int(r["id"]))
        if q is None:
            missing.append(r["id"])
            continue
        letter = r.get("answer")
        if letter not in ("A", "B", "C", "D") or "ABCD".index(letter) >= len(q.options or []):
            bad.append(r["id"])
            continue
        if q.answer_index is not None:
            skipped_answered.append(r["id"])
            continue
        q.answer_index = "ABCD".index(letter)
        q.answer_source = "ai_derived"
        q.explanation = (r.get("explanation") or "").strip() or None
        q.cross_check_status = "agreed"
        q.cross_check_secondary_answer = None
        q.review_status, q.reviewed_by, q.reviewed_at = "approved", reviewed_by, datetime.utcnow()
        filled += 1
    return {"filled": filled, "already_answered": skipped_answered, "missing": missing, "bad_answer": bad}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--reviewed-by", required=True)
    ap.add_argument("--dry-run", action="store_true", help="report what would change; write nothing")
    args = ap.parse_args(argv)
    rows = [json.loads(line) for line in open(args.file, encoding="utf-8") if line.strip()]
    db = SessionLocal()
    try:
        result = load(db, rows, args.reviewed_by)
        if args.dry_run:
            db.rollback()
        else:
            db.commit()
    finally:
        db.close()
    print(json.dumps({**result, "dry_run": args.dry_run}, indent=1))


if __name__ == "__main__":
    main()

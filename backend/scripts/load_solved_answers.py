"""Write answers solved outside the app (double-solved and checked) into esslce_questions.

Input: one JSON object per line, {"id": <esslce_questions.id>, "answer": "A".."D", "explanation": "..."}; a line with
"answer": null is skipped (reported under "no_answer").

What each kind of question gets:
  - No answer yet: the answer is filled with answer_source='ai_derived' (the origin stays internal; students are not
    told), cross_check_status='agreed', and review_status='approved' with reviewed_by=--reviewed-by, so it is served.
  - A publisher's key not yet checked (a model or pilot exam's own answer sheet): the key is confirmed when the
    record's letter is the same (approved, with the record's explanation). A different letter never replaces the key:
    the question is held (needs_review) with the record's letter kept in cross_check_secondary_answer, for a person.
  - An earlier AI answer whose cross-check never ran: confirmed when the letter matches; a different letter is
    reported under "conflict" and nothing changes.
  - Any other existing answer (official key, manual, checked AI answer) is never touched ("already_answered").
A question whose text has a known fault (exams.audit.text_faults) is filled or confirmed but stays needs_review, so a
person compares it with the page photo before students see it.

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
from exams.audit import text_faults  # noqa: E402
from exams.models import EsslceQuestion  # noqa: E402


def _approve(q: EsslceQuestion, explanation: str | None, reviewed_by: str) -> bool:
    """Marks q checked by both solvers; approves it unless its text has a known fault. Returns whether approved."""
    if explanation:
        q.explanation = explanation
    q.cross_check_status, q.cross_check_secondary_answer = "agreed", None
    if text_faults(q.flags):
        q.review_status, q.reviewed_by, q.reviewed_at = "needs_review", None, None
        return False
    q.review_status, q.reviewed_by, q.reviewed_at = "approved", reviewed_by, datetime.utcnow()
    return True


def load(db, rows: list[dict], reviewed_by: str) -> dict:
    out = {"filled": 0, "key_confirmed": 0, "key_disputed": [], "ai_confirmed": 0, "conflict": [],
           "held_for_text": [], "already_answered": [], "no_answer": [], "missing": [], "bad_answer": []}
    for r in rows:
        q = db.get(EsslceQuestion, int(r["id"]))
        if q is None:
            out["missing"].append(r["id"])
            continue
        letter = r.get("answer")
        if letter is None:
            out["no_answer"].append(r["id"])
            continue
        if letter not in ("A", "B", "C", "D") or "ABCD".index(letter) >= len(q.options or []):
            out["bad_answer"].append(r["id"])
            continue
        index = "ABCD".index(letter)
        explanation = (r.get("explanation") or "").strip() or None
        if q.answer_index is None:
            q.answer_index, q.answer_source = index, "ai_derived"
            q.explanation = None
            approved = _approve(q, explanation, reviewed_by)
            out["filled"] += 1
        elif q.answer_source == "publisher_key" and q.cross_check_status is None:
            if index != q.answer_index:
                q.cross_check_status, q.cross_check_secondary_answer = "disagreed", index
                q.review_status, q.reviewed_by, q.reviewed_at = "needs_review", None, None
                out["key_disputed"].append(r["id"])
                continue
            approved = _approve(q, explanation, reviewed_by)
            out["key_confirmed"] += 1
        elif q.answer_source == "ai_derived" and q.cross_check_status is None:
            if index != q.answer_index:
                out["conflict"].append(r["id"])
                continue
            approved = _approve(q, explanation, reviewed_by)
            out["ai_confirmed"] += 1
        else:
            out["already_answered"].append(r["id"])
            continue
        if not approved:
            out["held_for_text"].append(r["id"])
    return out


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

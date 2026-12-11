"""Apply approved answer-key corrections from an evaluation record to esslce_questions.

Input: a record like evaluation/key_corrections_2026-12-11.json, whose "corrections" list holds
{"id", "old_key", "new_key", "reason", "explanation"?}. A question is changed only when its stored answer
still equals old_key; one that already holds new_key is counted as done, and any other answer is reported
as a conflict and left alone. Corrected questions get answer_source='ai_derived' (a corrected key is no
longer the printed official key), reviewed_by='key_correction', and the explanation (or the reason when no
explanation is given).

    python scripts/apply_key_corrections.py evaluation/key_corrections_2026-12-11.json --dry-run
    python scripts/apply_key_corrections.py evaluation/key_corrections_2026-12-11.json
"""
import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.session import SessionLocal  # noqa: E402
from exams.models import EsslceQuestion  # noqa: E402

LETTERS = "ABCD"


def apply(db, corrections: list[dict]) -> dict:
    changed, done, conflict, missing = 0, 0, [], []
    for c in corrections:
        q = db.get(EsslceQuestion, int(c["id"]))
        if q is None:
            missing.append(c["id"])
            continue
        new = LETTERS.index(c["new_key"])
        if q.answer_index == new:
            done += 1
            continue
        if q.answer_index != LETTERS.index(c["old_key"]):
            conflict.append(c["id"])
            continue
        q.answer_index = new
        q.answer_source = "ai_derived"
        q.explanation = (c.get("explanation") or c["reason"]).strip()
        q.cross_check_status = "agreed"
        q.cross_check_secondary_answer = None
        q.review_status, q.reviewed_by, q.reviewed_at = "approved", "key_correction", datetime.utcnow()
        changed += 1
    return {"changed": changed, "already_corrected": done, "conflict": conflict, "missing": missing}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("record")
    ap.add_argument("--dry-run", action="store_true", help="report what would change; write nothing")
    args = ap.parse_args(argv)
    corrections = json.load(open(args.record, encoding="utf-8"))["corrections"]
    db = SessionLocal()
    try:
        result = apply(db, corrections)
        db.rollback() if args.dry_run else db.commit()
    finally:
        db.close()
    print(json.dumps({**result, "dry_run": args.dry_run}, indent=1))


if __name__ == "__main__":
    main()

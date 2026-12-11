"""Approve held-back exam questions whose stored answer was independently confirmed.

Input: a JSON record like evaluation/figure_checks_2026-12-11.json whose "approve" list holds
{"id", "key", "reason"}: `key` is the answer letter that was confirmed. A question is approved only when its
stored answer still equals `key`, so a question whose answer changed since the check is reported as a conflict
instead of being approved with an unchecked answer. The answer and its source are left as they are.

    python scripts/approve_checked_questions.py evaluation/figure_checks_2026-12-11.json --dry-run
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


def approve(db, entries: list[dict], who: str = "answer_check") -> dict:
    approved, already, conflict, missing = 0, 0, [], []
    for e in entries:
        q = db.get(EsslceQuestion, e["id"])
        if q is None:
            missing.append(e["id"])
            continue
        if q.answer_index is None or q.answer_index != LETTERS.index(e["key"]):
            conflict.append(e["id"])
            continue
        if q.review_status == "approved":
            already += 1
            continue
        q.review_status, q.reviewed_by, q.reviewed_at = "approved", who, datetime.utcnow()
        approved += 1
    db.flush()
    return {"approved": approved, "already_approved": already, "conflict": conflict, "missing": missing}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("record")
    ap.add_argument("--dry-run", action="store_true", help="report what would change; write nothing")
    args = ap.parse_args(argv)
    record = json.load(open(args.record, encoding="utf-8"))
    db = SessionLocal()
    try:
        result = approve(db, record["approve"])
        db.rollback() if args.dry_run else db.commit()
    finally:
        db.close()
    print(json.dumps({**result, "dry_run": args.dry_run}))


if __name__ == "__main__":
    main()

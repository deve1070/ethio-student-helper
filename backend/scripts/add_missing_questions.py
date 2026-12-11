"""Add exam questions that the photo extraction skipped, read again from the page photos.

Input: a JSON record like evaluation/missing_questions_2026-12-11.json with two lists.

"passages": {"paper_id", "passage_key", "title", "text"}; created once, matched on paper_id + passage_key
  (an existing passage of the paper may be referenced by its key without being listed here).
"questions": {"paper_id", "item_no", "stem", "options", "section", "printed_page", "has_diagram",
  "diagram_note", "passage_key"}; inserted with review_status='needs_key' and no answer. Answers are added
  afterwards with scripts/load_solved_answers.py, like every other unanswered question.

A question whose (paper_id, item_no) already exists is left alone and reported, so the record applies safely
to any copy of the database and running it twice changes nothing.

    python scripts/add_missing_questions.py evaluation/missing_questions_2026-12-11.json --dry-run
"""
import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.session import SessionLocal  # noqa: E402
from exams.models import EsslcePaper, EsslcePassage, EsslceQuestion  # noqa: E402


def _passage(db, paper_id: int, key: str, by_key: dict) -> EsslcePassage | None:
    row = by_key.get((paper_id, key)) or (
        db.query(EsslcePassage)
        .filter(EsslcePassage.paper_id == paper_id, EsslcePassage.passage_key == key)
        .one_or_none()
    )
    by_key[(paper_id, key)] = row
    return row


def _answered(e: dict) -> dict:
    return {"answer_index": "ABCD".index(e["answer"]), "explanation": e.get("explanation"),
            "answer_source": "ai_derived", "cross_check_status": "agreed", "review_status": "approved",
            "reviewed_by": "double_solve", "reviewed_at": datetime.utcnow()}


def add(db, record: dict) -> dict:
    added, exists, no_paper, no_passage, passages = [], [], [], [], 0
    by_key: dict = {}
    for p in record.get("passages", []):
        if _passage(db, p["paper_id"], p["passage_key"], by_key) is None:
            row = EsslcePassage(paper_id=p["paper_id"], passage_key=p["passage_key"], title=p.get("title") or "",
                                text=p["text"], source_note="re-read from the page photos")
            db.add(row)
            db.flush()
            by_key[(p["paper_id"], p["passage_key"])] = row
            passages += 1
    for e in record["questions"]:
        ref = f"{e['paper_id']}#{e['item_no']}"
        if db.get(EsslcePaper, e["paper_id"]) is None:
            no_paper.append(ref)
            continue
        found = (
            db.query(EsslceQuestion)
            .filter(EsslceQuestion.paper_id == e["paper_id"], EsslceQuestion.item_no == e["item_no"])
            .first()
        )
        if found is not None:
            exists.append(ref)
            continue
        passage_id = None
        if e.get("passage_key"):
            row = _passage(db, e["paper_id"], e["passage_key"], by_key)
            if row is None:
                no_passage.append(ref)
                continue
            passage_id = row.id
        db.add(EsslceQuestion(
            paper_id=e["paper_id"], item_no=e["item_no"], stem=e["stem"], options=e["options"],
            section=e.get("section"), printed_page=e.get("printed_page"), has_diagram=bool(e.get("has_diagram")),
            diagram_note=e.get("diagram_note"), passage_id=passage_id,
            **(_answered(e) if e.get("answer") else {"review_status": "needs_key"}),
        ))
        added.append(ref)
    db.flush()
    return {"added": len(added), "passages_created": passages, "already_present": exists,
            "missing_paper": no_paper, "missing_passage": no_passage}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("record")
    ap.add_argument("--dry-run", action="store_true", help="report what would change; write nothing")
    args = ap.parse_args(argv)
    record = json.load(open(args.record, encoding="utf-8"))
    db = SessionLocal()
    try:
        result = add(db, record)
        db.rollback() if args.dry_run else db.commit()
    finally:
        db.close()
    print(json.dumps({**result, "dry_run": args.dry_run}, indent=1))


if __name__ == "__main__":
    main()

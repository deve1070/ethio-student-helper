"""Apply re-extracted text (and answers) for exam questions whose stored text was found broken.

Input: a JSON record like evaluation/reextracted_questions_2026-12-11.json with two lists.

"questions": one entry per question
    {"id", "old_stem_md5", "action": "update" | "printed_issue" | "hide", "stem", "options", "answer",
     "printed_issue", "old_key", "explanation", "note"}
  update - replace stem/options with the text re-read from the page photo, set the answer and explanation
           (without "explanation" the stored one is kept),
           and approve. The stored answer source is kept when the answer is unchanged (an official key stays
           official); a changed answer is stored as 'ai_derived' with reviewed_by='key_correction'; a question
           that had no answer gets it as 'ai_derived', cross_check_status='agreed', reviewed_by='double_solve'
           (only answers two independent solvers agreed on are put in a record). "section", when present,
           replaces the stored heading (null or "" removes a wrongly attached heading).
  printed_issue - the printed question itself is faulty but still teaches something: no option is correct
           ({"kind": "no_correct_option", "correct_answer": ...}) or several are ({"kind":
           "multiple_correct", "accepted": [...]}). Replace stem/options with the text re-read from the photo,
           store printed_issue with answer_index NULL (the old key is kept in the record as old_key), set the
           explanation and approve; grading and the note shown to students come from exams/answer_key.py.
  hide   - the printed question cannot be used (unreadable, undefined, answer not confirmable): set
           review_status='needs_review' with a flag so it is no longer served. Nothing else changes.
"passages": {"paper_id", "passage_key", "title", "text", "question_ids"}; created once (matched on
  paper_id + passage_key) and linked to the listed questions.
"passage_repairs": {"paper_id", "passage_key", "old_text_md5", "text", "reason"}; replaces the text of an existing
  passage, only while its stored text still has the md5 recorded in old_text_md5 (otherwise a conflict).

A question whose stored stem no longer has the md5 recorded in old_stem_md5 is reported as a conflict and
left alone, so the record applies safely to any copy of the database and running it twice changes nothing.

    python scripts/apply_reextracted_questions.py evaluation/reextracted_questions_2026-12-11.json --dry-run
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.session import SessionLocal  # noqa: E402
from exams.models import EsslcePassage, EsslceQuestion  # noqa: E402

LETTERS = "ABCD"
HIDE_FLAG = "printed question is faulty (no single correct option)"


def md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _already_applied(q: EsslceQuestion, e: dict) -> bool:
    if e["action"] == "hide":
        return q.review_status == "needs_review" and HIDE_FLAG in (q.flags or [])
    if e["action"] == "printed_issue":
        return (q.stem, q.options, q.printed_issue, q.review_status, q.explanation) == (
            e["stem"], e["options"], e["printed_issue"], "approved", e["explanation"].strip())
    same_explanation = "explanation" not in e or q.explanation == e["explanation"].strip()
    same_section = "section" not in e or q.section == (e["section"] or None)
    return same_explanation and same_section and (q.stem, q.options, q.answer_index) == (
        e["stem"], e["options"], LETTERS.index(e["answer"]))


def apply(db, record: dict) -> dict:
    updated, issues, hidden, done, conflict, missing = 0, 0, 0, 0, [], []
    for e in record["questions"]:
        q = db.get(EsslceQuestion, int(e["id"]))
        if q is None:
            missing.append(e["id"])
            continue
        if _already_applied(q, e):
            done += 1
            continue
        if md5(q.stem) != e["old_stem_md5"]:
            conflict.append(e["id"])
            continue
        if e["action"] == "hide":
            q.review_status = "needs_review"
            q.flags = list(q.flags or []) + [HIDE_FLAG]
            hidden += 1
            continue
        if e["action"] == "printed_issue":
            q.stem, q.options = e["stem"], e["options"]
            q.answer_index, q.printed_issue, q.answer_source = None, e["printed_issue"], "ai_derived"
            q.cross_check_status, q.cross_check_secondary_answer = None, None
            q.explanation = e["explanation"].strip()
            q.flags = [f for f in (q.flags or []) if f != HIDE_FLAG] or None
            q.review_status, q.reviewed_by, q.reviewed_at = "approved", "reextract", datetime.utcnow()
            issues += 1
            continue
        q.stem, q.options = e["stem"], e["options"]
        if "section" in e:
            q.section = e["section"] or None
        new = LETTERS.index(e["answer"])
        if q.answer_index is None:
            q.answer_index, q.answer_source = new, "ai_derived"
            q.cross_check_status, q.reviewed_by = "agreed", "double_solve"
        elif q.answer_index != new:
            q.answer_index = new
            q.answer_source = "ai_derived"
            q.reviewed_by = "key_correction"
        elif q.answer_source is None:
            q.answer_source = "ai_derived"
        if "explanation" in e:  # a text-only repair leaves the stored explanation as it is
            q.explanation = e["explanation"].strip()
        q.review_status, q.reviewed_at = "approved", datetime.utcnow()
        q.reviewed_by = q.reviewed_by or "reextract"
        updated += 1
    passages = 0
    for p in record.get("passages", []):
        row = (
            db.query(EsslcePassage)
            .filter(EsslcePassage.paper_id == p["paper_id"], EsslcePassage.passage_key == p["passage_key"])
            .one_or_none()
        )
        if row is None:
            row = EsslcePassage(
                paper_id=p["paper_id"], passage_key=p["passage_key"], title=p["title"], text=p["text"],
                source_note="re-read from the page photos",
            )
            db.add(row)
            db.flush()
            passages += 1
        for qid in p["question_ids"]:
            db.get(EsslceQuestion, qid).passage_id = row.id
    repaired = 0
    for p in record.get("passage_repairs", []):
        ref = f"passage {p['paper_id']}/{p['passage_key']}"
        row = (
            db.query(EsslcePassage)
            .filter(EsslcePassage.paper_id == p["paper_id"], EsslcePassage.passage_key == p["passage_key"])
            .one_or_none()
        )
        if row is None:
            missing.append(ref)
        elif row.text == p["text"]:
            done += 1
        elif md5(row.text) != p["old_text_md5"]:
            conflict.append(ref)
        else:
            row.text = p["text"]
            repaired += 1
    return {"updated": updated, "printed_issue": issues, "hidden": hidden, "already_applied": done, "passages_created": passages,
            "passages_repaired": repaired, "conflict": conflict, "missing": missing}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("record")
    ap.add_argument("--dry-run", action="store_true", help="report what would change; write nothing")
    args = ap.parse_args(argv)
    record = json.load(open(args.record, encoding="utf-8"))
    db = SessionLocal()
    try:
        result = apply(db, record)
        db.rollback() if args.dry_run else db.commit()
    finally:
        db.close()
    print(json.dumps({**result, "dry_run": args.dry_run}, indent=1))


if __name__ == "__main__":
    main()

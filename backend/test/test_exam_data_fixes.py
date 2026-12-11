"""scripts/apply_key_corrections.py and scripts/apply_reextracted_questions.py against an in-memory SQLite
database: each changes a question only when it still holds the expected old value, reports conflicts, and a
second run changes nothing. Run from backend/:   python test/test_exam_data_fixes.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from db.models import Base  # noqa: E402
from exams.models import EsslceAttempt, EsslcePaper, EsslcePassage, EsslceQuestion, EsslceTopicLink  # noqa: E402
from scripts.apply_key_corrections import apply as apply_keys  # noqa: E402
from scripts.apply_reextracted_questions import HIDE_FLAG, md5  # noqa: E402
from scripts.apply_reextracted_questions import apply as apply_text  # noqa: E402

engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
Base.metadata.create_all(engine, tables=[EsslcePaper.__table__, EsslcePassage.__table__, EsslceQuestion.__table__,
                                         EsslceTopicLink.__table__, EsslceAttempt.__table__])
db = sessionmaker(bind=engine)()
paper = EsslcePaper(subject="physics", year_ec=2009, year_gc=2017)
db.add(paper)
db.flush()


def keyed(item, stem, key):
    q = EsslceQuestion(paper_id=paper.id, item_no=item, stem=stem, options=["a", "b", "c", "d"],
                       answer_index=key, answer_source="official_key", review_status="approved")
    db.add(q)
    return q


wrong = keyed(1, "Efflux speed doubles at?", 1)
moved = keyed(2, "Someone already changed this key", 3)
garbled = keyed(3, "Garbled stem", 0)
faulty = keyed(4, "Two options are identical", 1)
stale = keyed(5, "Text differs from the record", 2)
db.commit()

# ---- key corrections: change only when the stored key is still the old one
corr = [{"id": wrong.id, "old_key": "B", "new_key": "D", "reason": "v = sqrt(2gh), so 4h."},
        {"id": moved.id, "old_key": "A", "new_key": "C", "reason": "x"},
        {"id": 999, "old_key": "A", "new_key": "B", "reason": "x"}]
r = apply_keys(db, corr)
db.commit()
assert r == {"changed": 1, "already_corrected": 0, "conflict": [moved.id], "missing": [999]}, r
db.expire_all()
w = db.get(EsslceQuestion, wrong.id)
assert (w.answer_index, w.answer_source, w.reviewed_by, w.explanation) == (3, "ai_derived", "key_correction",
                                                                            "v = sqrt(2gh), so 4h."), w.__dict__
assert db.get(EsslceQuestion, moved.id).answer_index == 3, "a key that no longer matched old_key was changed"
assert apply_keys(db, corr)["already_corrected"] == 1, "second run must be a no-op"

# ---- re-extracted text: update, hide, conflict on a stem that changed since the record was made
record = {
    "questions": [
        {"id": garbled.id, "old_stem_md5": md5("Garbled stem"), "action": "update", "stem": "Clean stem",
         "options": ["w", "x", "y", "z"], "answer": "A", "explanation": "Because w."},
        {"id": faulty.id, "old_stem_md5": md5("Two options are identical"), "action": "hide"},
        {"id": stale.id, "old_stem_md5": md5("something else"), "action": "update", "stem": "S",
         "options": ["1", "2", "3", "4"], "answer": "B", "explanation": "e"},
    ],
    "passages": [{"paper_id": paper.id, "passage_key": "p2", "title": "Second passage", "text": "Body.",
                  "question_ids": [garbled.id]}],
}
r = apply_text(db, record)
db.commit()
assert r == {"updated": 1, "printed_issue": 0, "hidden": 1, "already_applied": 0, "passages_created": 1,
             "conflict": [stale.id], "missing": []}, r
db.expire_all()
g = db.get(EsslceQuestion, garbled.id)
assert (g.stem, g.options, g.answer_index, g.answer_source, g.explanation) == (
    "Clean stem", ["w", "x", "y", "z"], 0, "official_key", "Because w."), "unchanged key must stay official"
assert g.passage_id is not None
f = db.get(EsslceQuestion, faulty.id)
assert f.review_status == "needs_review" and HIDE_FLAG in f.flags and f.answer_index == 1
assert db.get(EsslceQuestion, stale.id).stem == "Text differs from the record"
r = apply_text(db, record)
db.commit()
assert (r["updated"], r["hidden"], r["already_applied"], r["passages_created"]) == (0, 0, 2, 0), r
assert db.query(EsslcePassage).count() == 1

# ---- the hidden question comes back as a printed_issue question: served, graded from printed_issue
issue = {"kind": "multiple_correct", "accepted": [1, 3]}
record["questions"][1] = {"id": faulty.id, "old_stem_md5": md5("Two options are identical"), "action": "printed_issue",
                          "stem": "Velocity?", "options": ["p", "q", "r", "q"], "printed_issue": issue, "old_key": "B",
                          "explanation": "Momentum is conserved."}
r = apply_text(db, record)
db.commit()
assert (r["printed_issue"], r["already_applied"], r["conflict"]) == (1, 1, [stale.id]), r
db.expire_all()
f = db.get(EsslceQuestion, faulty.id)
assert (f.answer_index, f.printed_issue, f.review_status, f.flags, f.options) == (
    None, issue, "approved", None, ["p", "q", "r", "q"]), f.__dict__
assert apply_text(db, record)["already_applied"] == 2
print("EXAM DATA FIX TESTS PASSED")

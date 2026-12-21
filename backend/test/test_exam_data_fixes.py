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
from scripts.add_missing_questions import add as add_missing  # noqa: E402
from scripts.apply_key_corrections import apply as apply_keys  # noqa: E402
from scripts.approve_checked_questions import approve as approve_checked  # noqa: E402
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
         "options": ["w", "x", "y", "z"], "answer": "A", "explanation": "Because w.",
         "diagram_note": "Arrow M points from gas to liquid.", "figure_page": 10},
        {"id": faulty.id, "old_stem_md5": md5("Two options are identical"), "action": "hide"},
        {"id": stale.id, "old_stem_md5": md5("something else"), "action": "update", "stem": "S",
         "options": ["1", "2", "3", "4"], "answer": "B", "explanation": "e"},
    ],
    "passages": [{"paper_id": paper.id, "passage_key": "p2", "title": "Second passage", "text": "Body.",
                  "question_ids": [garbled.id]}],
}
r = apply_text(db, record)
db.commit()
assert r == {"updated": 1, "printed_issue": 0, "hidden": 1, "photo_checked": 0, "already_applied": 0,
             "passages_created": 1, "passages_repaired": 0, "conflict": [stale.id], "missing": []}, r
db.expire_all()
g = db.get(EsslceQuestion, garbled.id)
assert (g.stem, g.options, g.answer_index, g.answer_source, g.explanation) == (
    "Clean stem", ["w", "x", "y", "z"], 0, "official_key", "Because w."), "unchanged key must stay official"
assert (g.diagram_note, g.figure_page) == ("Arrow M points from gas to liquid.", 10)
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
# ---- photo_checked marks a fault printed that way; hold repairs the text but keeps the question unserved
printed_dup = keyed(6, "Printed with two equal options", 0)
key_misfit = keyed(7, "Sign lost ? here", 1)
key_misfit.flags = ["the model marked unreadable text [?]", "needs_figure"]
db.commit()
checks = {"questions": [
    {"id": printed_dup.id, "old_stem_md5": md5("Printed with two equal options"), "action": "photo_checked",
     "codes": ["identical_options"]},
    {"id": key_misfit.id, "old_stem_md5": md5("Sign lost ? here"), "action": "update", "stem": "Sign lost - here",
     "options": ["a", "b", "c", "d"], "answer": "C", "explanation": "Proposed C.",
     "hold": "official key does not fit the printed numbers"},
]}
r = apply_text(db, checks)
db.commit()
assert (r["photo_checked"], r["updated"]) == (1, 1), r
db.expire_all()
d = db.get(EsslceQuestion, printed_dup.id)
assert (d.flags, d.review_status, d.stem) == (["photo_checked: identical_options"], "approved",
                                              "Printed with two equal options"), d.__dict__
k = db.get(EsslceQuestion, key_misfit.id)
# the proposed C is not stored: the official key B and its explanation wait for a person's decision
assert (k.stem, k.answer_index, k.answer_source, k.explanation, k.review_status, k.flags) == (
    "Sign lost - here", 1, "official_key", None, "needs_review",
    ["needs_figure", "hold: official key does not fit the printed numbers"]), k.__dict__
assert apply_text(db, checks)["already_applied"] == 2, "second run must be a no-op"
# the held question is then served as printed with no correct option: the hold flag goes, the old key is dropped
served = {"questions": [{"id": key_misfit.id, "old_stem_md5": md5("Sign lost - here"), "action": "printed_issue",
                         "stem": "Sign lost - here", "options": ["a", "b", "c", "d"], "old_key": "B",
                         "printed_issue": {"kind": "no_correct_option", "correct_answer": "e"}, "explanation": "Because e."}]}
assert apply_text(db, served)["printed_issue"] == 1
db.commit()
db.expire_all()
k = db.get(EsslceQuestion, key_misfit.id)
assert (k.answer_index, k.review_status, k.flags) == (None, "approved", ["needs_figure"]), k.__dict__

# ---- skipped questions added from the photos: inserted unanswered, existing items and bad references reported
missing = {
    "passages": [{"paper_id": paper.id, "passage_key": "P9", "title": "Rivers", "text": "Rivers flow."}],
    "questions": [
        {"paper_id": paper.id, "item_no": 9, "stem": "What flows?", "options": ["a", "b", "c", "d"],
         "printed_page": 4, "passage_key": "P9"},
        {"paper_id": paper.id, "item_no": 10, "stem": "Graph?", "options": ["a", "b", "c", "d"], "has_diagram": True,
         "diagram_note": "a v-t graph", "answer": "B", "explanation": "Because."},
        {"paper_id": paper.id, "item_no": 1, "stem": "dup", "options": ["a", "b", "c", "d"]},
        {"paper_id": paper.id, "item_no": 11, "stem": "x", "options": ["a", "b", "c", "d"], "passage_key": "nope"},
        {"paper_id": 999, "item_no": 1, "stem": "x", "options": ["a", "b", "c", "d"]},
    ],
}
r = add_missing(db, missing)
db.commit()
assert r == {"added": 2, "passages_created": 1, "already_present": [f"{paper.id}#1"],
             "missing_paper": ["999#1"], "missing_passage": [f"{paper.id}#11"]}, r
new = db.query(EsslceQuestion).filter_by(paper_id=paper.id, item_no=9).one()
assert (new.answer_index, new.review_status, new.passage_id is not None) == (None, "needs_key", True)
answered = db.query(EsslceQuestion).filter_by(paper_id=paper.id, item_no=10).one()
assert answered.has_diagram and (answered.answer_index, answered.answer_source, answered.review_status) == (
    1, "ai_derived", "approved")
r = add_missing(db, missing)
assert (r["added"], r["passages_created"], len(r["already_present"])) == (0, 0, 3), r
# ---- approval of independently checked answers: only while the stored answer still equals the checked one
held = db.query(EsslceQuestion).filter_by(paper_id=paper.id, item_no=10).one()
held.answer_index, held.review_status = 2, "needs_review"  # the item added above, re-held for this check
db.commit()
r = approve_checked(db, [{"id": held.id, "key": "C"}, {"id": new.id, "key": "A"}, {"id": 99999, "key": "A"}])
assert r == {"approved": 1, "already_approved": 0, "conflict": [new.id], "missing": [99999]}, r
assert held.review_status == "approved" and held.answer_index == 2
assert approve_checked(db, [{"id": held.id, "key": "C"}])["already_approved"] == 1
# ---- re-extraction of a question that had no answer: filled as double-solved, heading replaced, not a key correction
blank = EsslceQuestion(paper_id=paper.id, item_no=40, stem="Half a stem", options=["a", "b", "c", "d"],
                       section="wrong heading", review_status="needs_key")
db.add(blank)
db.commit()
r = apply_text(db, {"questions": [{"id": blank.id, "old_stem_md5": md5("Half a stem"), "action": "update",
                                    "stem": "Whole stem", "options": ["a", "b", "c", "d"], "section": "Map items",
                                    "answer": "C", "explanation": "Because."}]})
assert r["updated"] == 1, r
assert (blank.stem, blank.section, blank.answer_index, blank.answer_source, blank.cross_check_status,
        blank.reviewed_by, blank.review_status) == ("Whole stem", "Map items", 2, "ai_derived", "agreed",
                                                    "double_solve", "approved")
# ---- passage repair: replaced only while the stored text is the one that was checked
from exams.models import EsslcePassage  # noqa: E402
bad = EsslcePassage(paper_id=paper.id, passage_key="R1", title="", text="Real text. Stray sentence.")
db.add(bad)
db.commit()
fix = {"questions": [], "passage_repairs": [{"paper_id": paper.id, "passage_key": "R1", "text": "Real text.",
                                             "old_text_md5": md5("Real text. Stray sentence.")}]}
r = apply_text(db, fix)
assert (r["passages_repaired"], bad.text) == (1, "Real text."), r
assert apply_text(db, fix)["already_applied"] == 1
fix["passage_repairs"][0].update(text="Other.", old_text_md5=md5("not the stored text"))
assert apply_text(db, fix)["conflict"] == [f"passage {paper.id}/R1"]
# ---- a wrongly attached heading is removed when the record gives section null
r = apply_text(db, {"questions": [{"id": blank.id, "old_stem_md5": md5("Whole stem"), "action": "update", "section": None,
                                   "stem": "Whole stem again", "options": ["a", "b", "c", "d"], "answer": "C",
                                   "explanation": "Because."}]})
assert r["updated"] == 1 and blank.section is None, (r, blank.section)
# ---- a text-only repair without "explanation" keeps the stored explanation
blank.explanation = "Kept."
db.commit()
r = apply_text(db, {"questions": [{"id": blank.id, "old_stem_md5": md5("Whole stem again"), "action": "update",
                                   "stem": "Repaired stem", "options": ["a", "b", "c", "d"], "answer": "C"}]})
assert r["updated"] == 1 and (blank.stem, blank.explanation) == ("Repaired stem", "Kept."), r
print("EXAM DATA FIX TESTS PASSED")

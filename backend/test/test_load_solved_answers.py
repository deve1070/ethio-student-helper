"""scripts/load_solved_answers.py against an in-memory SQLite database: it fills unanswered questions, confirms a
publisher key only when the letter matches (a different letter holds the question and keeps the key), never overwrites
an official key, holds a question with a known text fault, rejects a letter the question has no option for, and a dry
run writes nothing. Run from backend/:   python test/test_load_solved_answers.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from db.models import Base  # noqa: E402
from exams.models import EsslceAttempt, EsslcePaper, EsslcePassage, EsslceQuestion, EsslceTopicLink  # noqa: E402
from scripts.load_solved_answers import load  # noqa: E402

engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
Base.metadata.create_all(engine, tables=[EsslcePaper.__table__, EsslcePassage.__table__, EsslceQuestion.__table__,
                                         EsslceTopicLink.__table__, EsslceAttempt.__table__])
db = sessionmaker(bind=engine)()
paper = EsslcePaper(subject="chemistry", year_ec=2014, year_gc=2022)
db.add(paper)
db.flush()
open_q = EsslceQuestion(paper_id=paper.id, item_no=1, stem="Which gas is inert?", options=["N2", "Ne", "O2", "H2"],
                        review_status="needs_key")
keyed = EsslceQuestion(paper_id=paper.id, item_no=2, stem="1 L equals?", options=["1 dm3", "10 dm3", "1 m3", "1 cm3"],
                       answer_index=0, answer_source="official_key", review_status="approved")
three = EsslceQuestion(paper_id=paper.id, item_no=3, stem="True or false?", options=["True", "False", "Both"],
                       review_status="needs_key")
pub_same = EsslceQuestion(paper_id=paper.id, item_no=4, stem="2 + 2?", options=["3", "4", "5", "6"],
                          answer_index=1, answer_source="publisher_key", review_status="needs_review")
pub_diff = EsslceQuestion(paper_id=paper.id, item_no=5, stem="3 + 3?", options=["6", "7", "8", "9"],
                          answer_index=2, answer_source="publisher_key", review_status="needs_review")
faulty = EsslceQuestion(paper_id=paper.id, item_no=6, stem="Pick one", options=["a", "a", "b", "c"],
                        review_status="needs_key", flags=["identical_options: two options are the same"])
skipped = EsslceQuestion(paper_id=paper.id, item_no=7, stem="?", options=["a", "b", "c", "d"], review_status="needs_key")
db.add_all([open_q, keyed, three, pub_same, pub_diff, faulty, skipped])
db.commit()

rows = [
    {"id": open_q.id, "answer": "B", "explanation": "Neon is a noble gas."},
    {"id": keyed.id, "answer": "C", "explanation": "wrong"},
    {"id": three.id, "answer": "D", "explanation": "no such option"},
    {"id": 999, "answer": "A"},
    {"id": pub_same.id, "answer": "B", "explanation": "Two plus two is four."},
    {"id": pub_diff.id, "answer": "A", "explanation": "Three plus three is six."},
    {"id": faulty.id, "answer": "C", "explanation": "b"},
    {"id": skipped.id, "answer": None, "problem": "figure missing"},
]

r = load(db, rows, "double_solve")
db.rollback()  # what --dry-run does
db.expire_all()
assert r == {"filled": 2, "key_confirmed": 1, "key_disputed": [pub_diff.id], "ai_confirmed": 0, "conflict": [],
             "held_for_text": [faulty.id], "already_answered": [keyed.id], "no_answer": [skipped.id],
             "missing": [999], "bad_answer": [three.id]}, r
assert db.get(EsslceQuestion, open_q.id).answer_index is None, "dry run wrote"

r = load(db, rows, "double_solve")
db.commit()
db.expire_all()
q = db.get(EsslceQuestion, open_q.id)
assert (q.answer_index, q.answer_source, q.review_status, q.reviewed_by, q.cross_check_status, q.explanation) == (
    1, "ai_derived", "approved", "double_solve", "agreed", "Neon is a noble gas."), q.__dict__
k = db.get(EsslceQuestion, keyed.id)
assert (k.answer_index, k.answer_source) == (0, "official_key"), "an official key was overwritten"
assert db.get(EsslceQuestion, three.id).answer_index is None
s = db.get(EsslceQuestion, pub_same.id)
assert (s.answer_index, s.answer_source, s.review_status, s.cross_check_status, s.explanation) == (
    1, "publisher_key", "approved", "agreed", "Two plus two is four."), "a matching publisher key was not confirmed"
d = db.get(EsslceQuestion, pub_diff.id)
assert (d.answer_index, d.answer_source, d.review_status, d.cross_check_status, d.cross_check_secondary_answer) == (
    2, "publisher_key", "needs_review", "disagreed", 0), "a disputed publisher key was replaced or served"
f = db.get(EsslceQuestion, faulty.id)
assert (f.answer_index, f.review_status) == (2, "needs_review"), "a question with a text fault was approved"
assert db.get(EsslceQuestion, skipped.id).answer_index is None
print("LOAD SOLVED ANSWERS TESTS PASSED")

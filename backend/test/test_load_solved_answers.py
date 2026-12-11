"""scripts/load_solved_answers.py against an in-memory SQLite database: it fills only unanswered questions,
never overwrites an existing answer, rejects a letter the question has no option for, and a dry run writes
nothing. Run from backend/:   python test/test_load_solved_answers.py"""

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
db.add_all([open_q, keyed, three])
db.commit()

rows = [
    {"id": open_q.id, "answer": "B", "explanation": "Neon is a noble gas."},
    {"id": keyed.id, "answer": "C", "explanation": "wrong"},
    {"id": three.id, "answer": "D", "explanation": "no such option"},
    {"id": 999, "answer": "A"},
]

r = load(db, rows, "double_solve")
db.rollback()  # what --dry-run does
db.expire_all()
assert r == {"filled": 1, "already_answered": [keyed.id], "missing": [999], "bad_answer": [three.id]}, r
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
print("LOAD SOLVED ANSWERS TESTS PASSED")

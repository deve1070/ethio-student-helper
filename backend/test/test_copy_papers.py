"""scripts/copy_papers_to_database.py on two SQLite databases: insert-only, repeatable, photos before rows.
Run from backend/:   python test/test_copy_papers.py"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from db.models import Base, Chunk, Textbook  # noqa: E402
from exams.models import EsslcePaper, EsslcePassage, EsslceQuestion, EsslceTopicLink  # noqa: E402
from scripts import copy_papers_to_database as C  # noqa: E402

TABLES = [m.__table__ for m in (Textbook, Chunk, EsslcePaper, EsslcePassage, EsslceQuestion, EsslceTopicLink)]


def database():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=TABLES)
    return sessionmaker(bind=engine, autoflush=False)()


stored = {}
C.storage.download = lambda bucket, key, **kw: stored.get(key)
C.storage.upload = lambda bucket, key, data, **kw: stored.__setitem__(key, data)
quiet = {"log": lambda *a: None}

src, dst = database(), database()
folder = Path(tempfile.mkdtemp()) / "english_2015_model_aaeb"
folder.mkdir()
(folder / "p03.jpg").write_bytes(b"photo")

# both databases have the national paper; the target's copy differs and must stay as it is
src.add(EsslcePaper(subject="english", year_ec=2015, title="local title"))
dst.add(EsslcePaper(subject="english", year_ec=2015, title="target title"))
dst.add(EsslcePaper(subject="biology", year_ec=2015))  # makes the ids of the two databases differ
model = EsslcePaper(subject="english", year_ec=2015, exam_kind="model", provider="aaeb", source_dir=str(folder))
passage = EsslcePassage(passage_key="P1", text="Once")
model.passages = [passage]
opts = ["a", "b", "c", "d"]
model.questions = [
    EsslceQuestion(item_no=1, stem="read", options=opts, answer_index=2, answer_source="ai_derived",
                   review_status="approved", passage=passage, flags=["photo_checked: x"],
                   links=[EsslceTopicLink(rank=1, grade=11, unit="Unit 1", textbook_id="t", vector_id="known"),
                          EsslceTopicLink(rank=2, grade=12, unit="Unit 2", textbook_id="t", vector_id="unknown")]),
    EsslceQuestion(item_no=2, stem="map", options=opts, has_diagram=True, printed_page=2, figure_page=3,
                   review_status="needs_review"),
]
src.add(model)
src.commit()
book = Textbook(grade=11, subject="english", title="English 11")
dst.add(book)
dst.flush()
dst.add(Chunk(textbook_id=book.id, vector_id="known"))
dst.commit()

# ---- without apply: reported, nothing written
r = C.copy_papers(src, dst, **quiet)
assert (r["papers"], r["already_there"], r["questions"], r["photos"], r["links_without_target_passage"]) == (1, 1, 2, 1, 1), r
assert dst.query(EsslcePaper).count() == 2 and dst.query(EsslceQuestion).count() == 0 and not stored

# ---- apply
C.copy_papers(src, dst, apply=True, **quiet)
new = dst.query(EsslcePaper).filter_by(exam_kind="model").one()
assert new.source_dir == "exams_out/english_2015_model_aaeb" and new.title == model.title
assert stored == {"exams_out/english_2015_model_aaeb/p03.jpg": b"photo"}  # the figure's page, not the question's
q1, q2 = new.questions
assert (q1.answer_index, q1.answer_source, q1.review_status, q1.flags) == (2, "ai_derived", "approved", ["photo_checked: x"])
assert q1.passage.paper_id == new.id and q1.passage.text == "Once"
assert q2.review_status == "needs_review" and q2.answer_index is None  # a hidden question stays hidden
assert [(x.unit, x.vector_id, x.textbook_id) for x in q1.links] == [("Unit 1", "known", "t"), ("Unit 2", None, None)]
assert dst.scalar(text("select count(*) from esslce_questions where flags is null")) == 1  # SQL NULL, not JSON null
assert {p.title for p in dst.query(EsslcePaper).filter_by(exam_kind="national", subject="english")} == {"target title"}

# ---- a second run changes nothing
r = C.copy_papers(src, dst, apply=True, **quiet)
assert r["papers"] == 0 and r["already_there"] == 2 and dst.query(EsslceQuestion).count() == 2

# ---- a stored photo with other content stops the paper before any row is written
other = database()
stored["exams_out/english_2015_model_aaeb/p03.jpg"] = b"other"
try:
    C.copy_papers(src, other, apply=True, only=["english_2015_model_aaeb"], **quiet)
    raise AssertionError("overwrote a stored photo")
except SystemExit:
    pass
assert other.query(EsslcePaper).count() == 0 and stored["exams_out/english_2015_model_aaeb/p03.jpg"] == b"other"

# ---- a missing local photo skips the paper
(folder / "p03.jpg").unlink()
r = C.copy_papers(src, other, apply=True, only=["english_2015_model_aaeb"], **quiet)
assert r["skipped_missing_photo"] == 1 and other.query(EsslcePaper).count() == 0

print("COPY PAPERS TESTS PASSED")

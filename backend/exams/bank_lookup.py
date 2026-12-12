"""Finds a student's typed or photographed question in the ESSLCE exam bank, so /v1/exam/solve can return
the bank's stored answer instead of re-deriving one from textbook chunks.

A bank question is returned only when every check passes:
  1. its vector in the exam collection (constants.EXAM_COLLECTION_NAME, written by store.index_questions) is
     within MATCH_DISTANCE of the student's text, same subject, among the CANDIDATES nearest;
  2. it is currently servable (store.eligible, read from the database: the index's metadata can be stale);
  3. all of its options appear in the student's text. Many past questions share a stem ("Which of the
     following is ...") and differ only in their options, so the stem alone does not identify a question;
  4. no number differs: the numbers in the student's text, counted with repeats, are exactly those of the
     stored stem and options together, plus at most the item number and the paper's year (a photo often
     shows them). Counting stem and options together matters: a changed stem number whose old value also
     appears in an option would pass a check that only looks for each stem number somewhere in the text.
     Embeddings barely register numbers (see exams/cache.py), so this check, not the distance, rejects a
     changed number.
Any failure returns None and the caller continues with its normal path.
"""
from collections import Counter

from config import constants
from exams.answer_key import printed_answer
from exams.cache import question_numbers
from exams.models import EsslceQuestion
from exams.store import eligible
from practice.validate import normalize, quote_in_passage
from retriever import vectorstore
from retriever.builder import RetrieverBuilder
from utils.logging import logger

MATCH_DISTANCE = 0.15
CANDIDATES = 5


def options_present(options: list[str], text: str) -> bool:
    """Every option appears in the text. An option of three or more words may differ slightly (OCR), via the
    same fuzzy check the answer gates use; a shorter one must appear word for word."""
    norm_text = normalize(text)
    words = set(norm_text.split())
    for opt in options or []:
        norm_opt = normalize(opt)
        if not norm_opt:
            return False
        if len(norm_opt.split()) >= 3:
            if not quote_in_passage(opt, text):
                return False
        elif not set(norm_opt.split()) <= words:
            return False
    return True


def numbers_consistent(q: EsslceQuestion, text: str) -> bool:
    expected = Counter(question_numbers(q.stem))
    for opt in q.options or []:
        expected.update(question_numbers(opt))
    found = Counter(question_numbers(text))
    if expected - found:  # a number of the question is missing or appears fewer times: it was changed
        return False
    extras = found - expected
    header = set(question_numbers(str(q.item_no)))
    if q.paper is not None:
        for year in (q.paper.year_ec, q.paper.year_gc):
            if year:
                header.update(question_numbers(str(year)))
    return all(n in header and count == 1 for n, count in extras.items())


class ExamBank:
    def __init__(self):
        self.vector_store = vectorstore.get_vector_store(
            collection_name=constants.EXAM_COLLECTION_NAME,
            embedding_function=RetrieverBuilder().embeddings,
        )

    def find(self, db, text: str, subject: str) -> EsslceQuestion | None:
        hits = self.vector_store.similarity_search_with_score(text, k=CANDIDATES, filter={"subject": subject})
        for doc, distance in hits:
            if distance > MATCH_DISTANCE:
                break  # nearest first
            qid = (doc.metadata or {}).get("question_id")
            q = db.get(EsslceQuestion, int(qid)) if qid is not None else None
            if q is None or not eligible(q) or q.paper.exam_kind != "national":
                continue  # a pilot/model question is not reported as "from the national exam" (plan: model_and_pilot_exams)
            if not options_present(q.options, text):
                continue
            if not numbers_consistent(q, text):
                logger.info(f"Exam bank question {q.id} is close (distance={distance:.3f}) but a number differs; not used")
                continue
            logger.info(f"Exam bank hit: question {q.id} (distance={distance:.3f})")
            return q
        return None


def answer_text(q: EsslceQuestion) -> str:
    """What the student sees: where the question is from, the correct option's text (not its letter: printed
    booklets shuffle the options), and the stored explanation when there is one."""
    parts = [
        f"This question is from the {q.paper.title} (question {q.item_no}).",
        f"**Answer:** {printed_answer(q)}",
    ]
    if q.explanation:
        parts.append(q.explanation)
    return "\n\n".join(parts)


import re
import unicodedata
import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from config import constants
from db.models import ExamAnswer, ExamQuestion
from retriever.builder import RetrieverBuilder
from retriever import vectorstore
from utils.logging import logger


CACHE_DISTANCE_THRESHOLD = 0.15
CACHE_CANDIDATES = 5  # nearest cached questions checked; the closest may differ in a number while another matches

_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def question_numbers(text: str) -> list[Decimal]:
    """Every number in a question, in order, as values (so "2.50" equals "2.5" and "07" equals "7").
    NFKC first turns superscript and other compatibility digits into plain ones, so "x²" reads as "x2".
    Digits inside words count too ("CO2", "l1"): they are part of what the question asks."""
    return [Decimal(tok) for tok in _NUMBER.findall(unicodedata.normalize("NFKC", text))]


class ExamCache:
    def __init__(self):
        self.embeddings = RetrieverBuilder().embeddings
        self.vector_store = vectorstore.get_vector_store(
            collection_name=constants.EXAM_CACHE_COLLECTION_NAME,
            embedding_function=self.embeddings,
        )

    def find_cached_answer(
        self, db: Session, question_text: str, grade: int, subject: str
    ) -> tuple[ExamQuestion, ExamAnswer] | None:
        """Return a cached (question, answer) pair for the same grade + subject when a cached question is
        within CACHE_DISTANCE_THRESHOLD AND contains exactly the same numbers in the same order. None on miss.

        The number check exists because embeddings barely register numbers: measured on 300 past maths,
        physics and chemistry stems with one number changed, every changed copy came within 0.011 of the
        original (evaluation suite cache_neardup), so distance alone would serve the answer to a
        different calculation."""
        hits = self.vector_store.similarity_search_with_score(
            question_text,
            k=CACHE_CANDIDATES,
            filter={"$and": [{"grade": grade}, {"subject": subject}]},
        )
        wanted = question_numbers(question_text)
        for doc, distance in hits:
            if distance > CACHE_DISTANCE_THRESHOLD:
                break  # results come nearest first
            exam_question_id = doc.metadata.get("exam_question_id")
            question = db.get(ExamQuestion, uuid.UUID(exam_question_id)) if exam_question_id else None
            if question is None or not question.answers:
                continue
            if question_numbers(question.question_text) != wanted:
                logger.info(f"Cached question {question.id} is close (distance={distance:.3f}) but its numbers differ; not used")
                continue
            answer = sorted(question.answers, key=lambda a: a.created_at)[-1]
            logger.info(f"Cache hit for exam question {question.id} (distance={distance:.3f})")
            return question, answer
        return None

    def store_new_answer(
        self,
        db: Session,
        question_text: str,
        grade: int,
        subject: str,
        exam_year: int | None,
        answer_text: str,
        citation_chunk_ids: list[uuid.UUID],
    ) -> tuple[ExamQuestion, ExamAnswer]:
        """Persist a freshly generated answer as the new canonical cache
        entry for this question, and index the question text so future
        submissions can find it via similarity search.
        """
        question = ExamQuestion(
            grade=grade,
            subject=subject,
            exam_year=exam_year,
            question_text=question_text,
        )
        db.add(question)
        db.flush()  # assigns question.id before we reference it below

        answer = ExamAnswer(
            exam_question_id=question.id,
            answer_text=answer_text,
            citation_chunk_ids=citation_chunk_ids or None,
            # auto_verified because it passed the workflow's own
            # verification_agent step; a human-review queue on top of
            # this is worth adding before fully trusting the cache
            verification_status="auto_verified",
        )
        db.add(answer)

        self.vector_store.add_texts(
            texts=[question_text],
            metadatas=[
                {
                    "exam_question_id": str(question.id),
                    "grade": grade,
                    "subject": subject,
                }
            ],
            ids=[str(question.id)],
        )
        db.commit()
        logger.info(f"Cached new exam answer for question {question.id}")
        return question, answer

    def bump_times_asked(self, db: Session, question: ExamQuestion) -> None:
        question.times_asked += 1
        db.commit()

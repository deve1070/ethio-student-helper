import time
import uuid

from agents.metrics import record_answer_metric
from agents.workflow import AgentWorkflow
from auth.dependencies import get_current_user
from db.models import Textbook, User
from db.session import get_db
from exams import bank_lookup
from exams.cache import ExamCache
from exams.ocr import extract_text_from_base64_image
from fastapi import APIRouter, Depends, HTTPException
from llm.client import LLMClient
from llm.retry import LLMUnavailableError
from payments.entitlement import check_entitlement, record_free_action
from pydantic import BaseModel, Field, model_validator
from retriever.builder import RetrieverBuilder
from retriever.decompose import DecomposingRetriever
from sqlalchemy.orm import Session
from utils.logging import logger
from utils.subjects import resolve_subject

router = APIRouter(prefix="/v1/exam", tags=["exam"])

_retriever_builder = RetrieverBuilder()
_workflow = AgentWorkflow()
_cache = ExamCache()
_bank = bank_lookup.ExamBank()
# Splits broad questions ("what are the trends in...") into separate searches.
_planner_llm = LLMClient(temperature=0, max_tokens=800)


class ExamSolveRequest(BaseModel):
    grade: int = Field(12, ge=12, le=12)
    subject: str = Field(..., min_length=1)
    exam_year: int | None = None
    question_text: str | None = None
    image_base64: str | None = None

    @model_validator(mode="after")
    def _one_input_required(self):
        if not self.question_text and not self.image_base64:
            raise ValueError("Provide either question_text or image_base64.")
        return self


class Citation(BaseModel):
    textbook: str
    unit: str
    page: str | None = None


class ExamSolveResponse(BaseModel):
    exam_question_id: (
        uuid.UUID | None
    )  # None when the answer was not stored (no_match / unverified / exam_bank)
    # set when the question was found in the past-paper bank (source "exam_bank"): the EsslceQuestion id, so a
    # client can open that question's own explain-more / ask flow
    exam_bank_question_id: int | None = None
    answer: str
    citations: list[Citation]

    source: str


@router.post("/solve", response_model=ExamSolveResponse)
def solve(
    request: ExamSolveRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ExamSolveResponse:
    started = time.monotonic()
    available = sorted(
        {
            s
            for (s,) in db.query(Textbook.subject)
            .filter(Textbook.grade == request.grade)
            .distinct()
        }
    )
    subject, suggestion = resolve_subject(request.subject, available)
    if subject is None:
        hint = f" Did you mean '{suggestion}'?" if suggestion else ""
        raise HTTPException(
            status_code=400,
            detail=(
                f"No textbook for subject '{request.subject}' in grade {request.grade}.{hint} "
                f"Available: {', '.join(available) or 'none yet'}."
            ),
        )

    question_text = request.question_text or extract_text_from_base64_image(
        request.image_base64
    )

    banked = _bank.find(db, question_text, subject)
    if banked is not None:
        # A past ESSLCE question with an approved answer: served from the bank, free, no model call.
        record_answer_metric(db, "exam_solve", request.grade, subject, "exam_bank", started)
        return ExamSolveResponse(
            exam_question_id=None,
            exam_bank_question_id=banked.id,
            answer=bank_lookup.answer_text(banked),
            citations=[],
            source="exam_bank",
        )

    cached = _cache.find_cached_answer(db, question_text, request.grade, subject)
    if cached is not None:
        # Cached answers are always free - for everyone, subscribed or not - since serving one
        # costs nothing beyond the DB lookup; never gated, never consumes a free action.
        question, answer = cached
        _cache.bump_times_asked(db, question)
        db.commit()
        record_answer_metric(db, "exam_solve", request.grade, subject, "cache", started)

        return ExamSolveResponse(
            exam_question_id=question.id,
            answer=answer.answer_text,
            citations=[
                Citation(**c)
                for c in _workflow.citation_agent.resolve_chunk_ids(
                    answer.citation_chunk_ids or []
                )
            ],
            source="cache",
        )

    logger.info(
        f"Cache miss for exam question in grade={request.grade}, subject={subject}; generating"
    )

    # Every fresh solve is inherently a never-before-asked question - no resource_key dedup
    # makes sense here (unlike notes/elaborate, there's nothing stable to re-view for free).
    needs_charge = check_entitlement(db, user, "exam_solve", None)

    retriever = _retriever_builder.build_textbook_retriever(
        grade=request.grade, subject=subject
    )
    retriever = DecomposingRetriever(
        retriever, _planner_llm
    )  # broad questions -> several searches
    try:
        # not a past exam question: teach how to solve it instead of solving it (D16, educational policy)
        result = _workflow.full_pipeline(question=question_text, retriever=retriever, mode="tutor")
    except LLMUnavailableError as e:
        # The AI service was busy or unreachable: nothing is cached, nothing is charged.
        record_answer_metric(db, "exam_solve", request.grade, subject, "llm_unavailable", started)
        raise HTTPException(
            status_code=503,
            detail="The AI service is busy or unreachable right now. Please try again in a minute.",
        ) from e
    if not result.get("draft_answer"):
        record_answer_metric(db, "exam_solve", request.grade, subject, "no_answer", started, result)
        raise HTTPException(
            status_code=422, detail="Could not generate an answer for this question."
        )

    if result.get("is_relevant") is False:
        # The textbooks have nothing on this. The "not related" reply must not become the
        # cached canonical answer for this question, and the student must not be charged a
        # free action for it.
        record_answer_metric(db, "exam_solve", request.grade, subject, "no_match", started, result)
        return ExamSolveResponse(
            exam_question_id=None,
            answer=result["draft_answer"],
            citations=[],
            source="no_match",
        )

    if result.get("verification_status") in ("ERROR", "FAIL"):
        # ERROR: the checker could not run (rate limit / network) - nothing is known either
        # way. FAIL: the checker DID run and found the draft unsupported, and re-research
        # already used up its retries (agents/workflow.py's MAX_RESEARCH_ATTEMPTS) without
        # fixing it - previously this fell through to the exact same caching/charging path
        # as a passed answer despite being self-flagged as unsupported. Neither is cached as
        # the canonical answer, and the student is not charged a free action for either.
        record_answer_metric(db, "exam_solve", request.grade, subject, "unverified", started, result)
        return ExamSolveResponse(
            exam_question_id=None,
            answer=result["draft_answer"],
            citations=[Citation(**c) for c in result.get("citations", [])],
            source="unverified",
        )

    citations = result.get("citations", [])
    chunk_ids = [uuid.UUID(c["chunk_id"]) for c in citations if c.get("chunk_id")]

    question, answer = _cache.store_new_answer(
        db,
        question_text=question_text,
        grade=request.grade,
        subject=subject,
        exam_year=request.exam_year,
        answer_text=result["draft_answer"],
        citation_chunk_ids=chunk_ids,
    )
    db.commit()
    if needs_charge:
        record_free_action(db, user, "exam_solve", None)
    record_answer_metric(db, "exam_solve", request.grade, subject, "answered", started, result)

    return ExamSolveResponse(
        exam_question_id=question.id,
        answer=answer.answer_text,
        citations=[Citation(**c) for c in citations],
        source="generated",
    )

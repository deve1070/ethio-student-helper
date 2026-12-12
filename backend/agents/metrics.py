"""Content-free quality metrics for AI answers (db.models.AnswerMetric).

record_answer_metric(db, endpoint, grade, subject, outcome, started, result) writes one row. It never
stores the question, the answer or who asked. A failure to write a metric is logged and the database
session rolled back; it never changes the answer the student receives.
"""
import logging
import time

from config.settings import settings
from db.models import AnswerMetric

logger = logging.getLogger(__name__)


def outcome_for(result: dict) -> str:
    """What the student received from a finished AgentWorkflow result: "no_answer" (nothing usable),
    "no_match" (the textbooks had nothing relevant), "unverified" (the verifier failed after the retries,
    or could not run) or "answered" (the verifier passed). Shared by /v1/explain and the evaluation runner."""
    if not result.get("draft_answer"):
        return "no_answer"
    if result.get("is_relevant") is False:
        return "no_match"
    if result.get("verification_status") in ("FAIL", "ERROR"):
        return "unverified"
    return "answered"


def record_answer_metric(db, endpoint: str, grade: int | None, subject: str | None, outcome: str,
                         started: float, result: dict | None = None) -> None:
    result = result or {}
    try:
        db.add(AnswerMetric(
            endpoint=endpoint,
            grade=grade,
            subject=subject,
            outcome=outcome,
            verification_status=result.get("verification_status") or None,
            research_attempts=result.get("research_attempts"),
            documents_retrieved=result.get("documents_retrieved"),
            citations=len(result["citations"]) if "citations" in result else None,
            latency_ms=int((time.monotonic() - started) * 1000),
            answer_model=settings.GROQ_MODEL if outcome not in ("cache", "exam_bank") else None,
            verifier_model=settings.GEMINI_CHAT_MODEL if result.get("verification_status") else None,
        ))
        db.commit()
    except Exception as e:  # noqa: BLE001 - a lost metric must never cost the student their answer
        logger.warning("could not record answer metric: %s", e)
        db.rollback()

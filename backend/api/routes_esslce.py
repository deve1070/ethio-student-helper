"""Student-facing serving endpoint for the ESSLCE (Grade-12 national exam) past-paper bank.

Stateless and mode-agnostic by design: /answer always grades immediately and returns the full result.
"Practice, one question at a time" vs "whole exam, see results at the end" is a client-side UX choice
(the Telegram bot decides when to SHOW a result it already has) - not something this router branches on,
except to record which mode an attempt was made in (`EsslceAttempt.mode`, informational only).

eligible() (backend/exams/store.py) is the ONLY gate for what a student can ever be served - reused here,
never reimplemented, so there is exactly one definition of "safe to show a student."
"""

import base64
from types import SimpleNamespace

from auth.dependencies import get_current_user, require_student_or_bot
from config import constants
from config.constants import CALCULATION_SUBJECTS, ESSLCE_SKILL_STRAND_SUBJECTS, subject_visible
from db.models import User
from db.session import get_db
from exams.answer_key import answer_note, correct_indices
from exams.answer_key import is_correct as key_is_correct
from exams.latex_render import contains_latex_math, render_latex_png
from exams.models import EsslceAttempt, EsslcePaper, EsslcePassage, EsslceQuestion, EsslceTopicLink
from explanations.wrong_choice import WrongChoiceNote, as_response, esslce_context, get_or_create_note, note_for, note_llm
from exams.store import (
    MIN_ATTEMPTS_FOR_SIGNAL,
    ask_about_question,
    best_unit,
    diagnostic_questions,
    eligible,
    eligible_filter,
    eligible_skill_strands,
    eligible_units,
    get_or_create_elaboration,
    question_page_image,
    recommend_focus,
    skill_strand,
    student_progress,
    review_due_ids,
    get_or_create_unit_insight,
    unit_exam_stats,
)
from fastapi import APIRouter, Depends, HTTPException
from llm.client import LLMClient
from payments.entitlement import check_entitlement, record_free_action
from practice.selection import classify_level, daily_trend, pick_questions
from pydantic import BaseModel, Field
from retriever.builder import RetrieverBuilder
from retriever import vectorstore
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload
from typing import Literal

router = APIRouter(prefix="/v1/esslce", tags=["esslce"])

# The embeddings model (HuggingFace, loaded once - the expensive part) is cached for the process, matching
# retriever/builder.py's own RetrieverBuilder. Built fresh per request, matching
# retriever/builder.py's build_textbook_retriever - cheap (a pgvector connection, not an embeddings load).
_embeddings = RetrieverBuilder().embeddings


def _fresh_textbook_store():
    return vectorstore.get_vector_store(
        collection_name=constants.TEXTBOOK_COLLECTION_NAME,
        embedding_function=_embeddings,
    )


# ---- request / response models ------------------------------------------
# Which section of the app a request comes from: national ESSLCE exams, model exams or pilot exams
# (docs/dev_plans/exam_kind_sections.md). Every read that picks questions for a student is limited to one kind,
# so the three are never mixed.
ExamKind = Literal["national", "pilot", "model"]


class EsslceQuestionOut(BaseModel):
    id: int
    item_no: int
    paper_title: str  # the paper's descriptive name (exams/identity.py), shown instead of a client-built label
    exam_kind: str  # "national" | "pilot" | "model"
    year_ec: int  # which exam this question is from, alongside item_no - needed once
    # questions from several years are pooled together (e.g. "practice by unit")
    booklet_code: str | None = None  # which printed/shuffled copy, when the source paper has one
    section: str | None = None  # the section heading + directions this question's own group was printed under
    stem: str
    options: list[str]
    passage_text: str | None = None
    passage_title: str | None = None  # the exam's own title for the passage ("Passage I", ...); often unset
    unit: str | None = None
    skill: str | None = None  # the skill-strand axis (English/SAT); unit and skill are never both set
    diagram_image_base64: str | None = None  # the real source page photo, only set for a has_diagram item
    stem_image_base64: str | None = None  # the stem+options rendered as one image, only set when either
    # contains LaTeX math a plain Telegram text message can't render (the web app ignores this field -
    # it already renders the same math client-side via MathText/KaTeX, same as explanation_image_base64/
    # content_image_base64 below, which exist purely for the bot's benefit too)


class NextRequest(BaseModel):
    subject: str = Field(..., min_length=1)
    kind: ExamKind
    paper_id: int | None = None  # set -> "whole exam" mode: every eligible question of this paper, in order
    stream: str | None = None
    unit: str | None = None  # pool across every year's questions linked to this one textbook unit
    grade: int | None = None  # disambiguates a unit name that recurs across grades; ignored if unit is unset
    skill: str | None = None  # pool across every year's questions in this one skill strand (English, SAT)
    incorrect_only: bool = False  # pool across every year's questions this student's LATEST attempt got wrong
    review_due: bool = False  # only questions due for spaced review today (exams/store.py's review_due)
    count: int = Field(5, ge=1, le=50)  # ignored when paper_id is set


class NextResponse(BaseModel):
    paper_id: int | None
    questions: list[EsslceQuestionOut]


class AnswerRequest(BaseModel):
    question_id: int
    chosen_index: int = Field(..., ge=0, le=3)
    mode: Literal["practice", "exam", "diagnostic"] = "practice"


class AnswerResponse(BaseModel):
    is_correct: bool
    correct_indices: list[int]  # empty when no printed option is correct
    answer_note: str | None = None  # set only for a faulty printed question (exams/answer_key.py)
    explanation: str | None
    supporting_quote: str | None
    explanation_image_base64: str | None = None  # set only for a calculation-subject explanation that rendered
    why_wrong: WrongChoiceNote | None = None  # only when the answer was wrong and a note is already stored


class ElaborateRequest(BaseModel):
    question_id: int


class WhyWrongRequest(BaseModel):
    question_id: int
    chosen_index: int = Field(..., ge=0, le=3)


class Citation(BaseModel):
    textbook: str
    grade: int
    subject: str
    unit_or_chapter: str | None = None
    section: str | None = None
    page_start: int | None = None
    page_end: int | None = None


class ElaborateResponse(BaseModel):
    content: str
    is_calculation: bool
    content_image_base64: str | None = None
    citation: Citation | None = None  # None for a calculation subject, or a reading-comprehension question


class UnitProgress(BaseModel):
    grade: int
    unit: str
    attempted: int
    correct: int
    accuracy: float
    level: str


class SkillProgress(BaseModel):
    skill: str
    attempted: int
    correct: int
    accuracy: float
    level: str


class Recommendation(BaseModel):
    kind: Literal["unit", "skill"]
    grade: int | None
    unit: str | None
    skill: str | None
    attempted: int
    correct: int
    accuracy: float


class TrendPoint(BaseModel):
    date: str
    attempts: int
    accuracy: float | None


class ProgressResponse(BaseModel):
    subject: str
    attempted: int
    correct: int
    units: list[UnitProgress]
    skills: list[SkillProgress]
    recommendation: Recommendation | None
    trend: list[TrendPoint]


class MistakeItem(BaseModel):
    question_id: int
    item_no: int
    paper_title: str
    exam_kind: str
    year_ec: int
    booklet_code: str | None = None
    section: str | None = None
    stem: str
    options: list[str]
    passage_text: str | None = None  # a Reading Comprehension item's passage - must always precede the stem
    passage_title: str | None = None
    chosen_index: int
    correct_indices: list[int]
    answer_note: str | None = None  # set only for a faulty printed question (exams/answer_key.py)
    explanation: str | None
    explanation_image_base64: str | None = None  # set only for a calculation-subject explanation that rendered
    unit: str | None
    skill: str | None
    why_wrong: WrongChoiceNote | None = None  # only when a note is already stored


@router.get("/mistakes", response_model=list[MistakeItem])
def mistakes(
    subject: str, kind: ExamKind, count: int = 20, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[MistakeItem]:
    """This student's most recently wrong answers in this subject's papers of one exam kind (latest attempt per
    question only), newest first. Only questions still eligible() are shown - the same gate /next and /answer use, so a
    question withdrawn since being attempted never resurfaces here."""
    is_calculation = subject in CALCULATION_SUBJECTS
    paper_ids = [
        p.id
        for p in db.query(EsslcePaper.id).filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind == kind).all()
    ]
    if not paper_ids:
        return []
    rows = (
        db.query(
            EsslceAttempt.question_id, EsslceAttempt.is_correct, EsslceAttempt.chosen_index,
            EsslceAttempt.created_at,
        )
        .filter(EsslceAttempt.user_id == user.id, EsslceAttempt.paper_id.in_(paper_ids))
        .order_by(EsslceAttempt.created_at)
        .all()
    )
    latest: dict[int, tuple[bool, int, object]] = {}
    for qid, ok, idx, ts in rows:
        latest[qid] = (ok, idx, ts)  # ordered by time, so the latest attempt wins
    wrong_ids = sorted(
        (qid for qid, (ok, _idx, _ts) in latest.items() if not ok),
        key=lambda qid: latest[qid][2],
        reverse=True,
    )
    if not wrong_ids:
        return []
    # Same N+1 fix as _build_outputs below: best_unit(q) reads q.links, and q.paper.* is read directly
    # a few lines down - both lazy-loaded without this.
    questions = {
        q.id: q
        for q in db.query(EsslceQuestion)
        .options(joinedload(EsslceQuestion.paper), selectinload(EsslceQuestion.links))
        .filter(EsslceQuestion.id.in_(wrong_ids))
        .all()
    }
    passage_ids = {q.passage_id for q in questions.values() if q.passage_id}
    passages = {
        p.id: p
        for p in (db.query(EsslcePassage).filter(EsslcePassage.id.in_(passage_ids)).all() if passage_ids else [])
    }
    out = []
    for qid in wrong_ids:
        q = questions.get(qid)
        if q is None or not eligible(q):
            continue
        unit_info = best_unit(q)
        passage = passages.get(q.passage_id) if q.passage_id else None
        image_b64 = None
        if is_calculation and q.explanation:
            png = render_latex_png(q.explanation)
            if png:
                image_b64 = base64.b64encode(png).decode()
        out.append(
            MistakeItem(
                question_id=q.id,
                item_no=q.item_no,
                paper_title=q.paper.title,
                exam_kind=q.paper.exam_kind,
                year_ec=q.paper.year_ec,
                booklet_code=q.paper.booklet_code,
                section=q.section,
                stem=q.stem,
                options=list(q.options or []),
                passage_text=passage.text if passage else None,
                passage_title=passage.title if passage else None,
                chosen_index=latest[qid][1],
                correct_indices=correct_indices(q),
                answer_note=answer_note(q),
                explanation=q.explanation,
                explanation_image_base64=image_b64,
                unit=unit_info[1] if unit_info else None,
                skill=skill_strand(q) if unit_info is None else None,
                why_wrong=as_response(note_for(q, q.stem, latest[qid][1]), latest[qid][1]),
            )
        )
        if len(out) >= min(count, 50):
            break
    return out


class ExamSummaryRequest(BaseModel):
    paper_id: int


class ExamSummaryItem(BaseModel):
    item_no: int
    question_id: int
    chosen_index: int
    is_correct: bool
    correct_indices: list[int]
    answer_note: str | None = None  # set only for a faulty printed question (exams/answer_key.py)


class ExamSummaryResponse(BaseModel):
    paper_id: int
    attempted: int
    correct: int
    total_eligible: int
    results: list[ExamSummaryItem]


# ---- helpers --------------------------------------------------------------
def _build_outputs(db: Session, questions: list[EsslceQuestion]) -> list[EsslceQuestionOut]:
    # best_unit(q) below reads q.links, and this function itself reads q.paper.* - both relationships
    # default to lazy="select", so without eager loading, every question served here costs 2 extra
    # round trips (confirmed live: /next's default count=5 took ~5.5s before this fix, on a connection
    # with ~500ms round-trip latency - the same N+1 pattern just fixed in exams/store.py's
    # student_progress). Every /next, /diagnostic, and paper-mode caller ends up here, so eager-loading
    # once at this shared choke point - by re-querying the same ids with the relationships attached -
    # fixes it for all of them at once rather than requiring each caller to remember to.
    ids = [q.id for q in questions]
    if ids:
        by_id = {
            q.id: q
            for q in db.query(EsslceQuestion)
            .options(joinedload(EsslceQuestion.paper), selectinload(EsslceQuestion.links))
            .filter(EsslceQuestion.id.in_(ids))
            .all()
        }
        questions = [by_id[q.id] for q in questions if q.id in by_id]

    passage_ids = {q.passage_id for q in questions if q.passage_id}
    passages = {}
    if passage_ids:
        passages = {
            p.id: p
            for p in db.query(EsslcePassage).filter(EsslcePassage.id.in_(passage_ids)).all()
        }
    out = []
    for q in questions:
        unit_info = best_unit(q)
        passage = passages.get(q.passage_id) if q.passage_id else None
        image_b64 = None
        if q.has_diagram:
            png = question_page_image(q)
            if png:
                image_b64 = base64.b64encode(png).decode()
        options = list(q.options or [])
        stem_image_b64 = None
        if contains_latex_math(q.stem) or any(contains_latex_math(o) for o in options):
            lettered = "\n".join(f"{L}) {opt}" for L, opt in zip("ABCD", options))
            png = render_latex_png(f"{q.stem}\n\n{lettered}")
            if png:
                stem_image_b64 = base64.b64encode(png).decode()
        out.append(
            EsslceQuestionOut(
                id=q.id,
                item_no=q.item_no,
                paper_title=q.paper.title,
                exam_kind=q.paper.exam_kind,
                year_ec=q.paper.year_ec,
                booklet_code=q.paper.booklet_code,
                section=q.section,
                stem=q.stem,
                options=options,
                passage_text=passage.text if passage else None,
                passage_title=passage.title if passage else None,
                unit=unit_info[1] if unit_info else None,
                skill=skill_strand(q) if unit_info is None else None,
                diagram_image_base64=image_b64,
                stem_image_base64=stem_image_b64,
            )
        )
    return out


# ---- routes -----------------------------------------------------------------
@router.get("/subjects")
def subjects(kind: ExamKind, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """Subjects with at least one eligible (approved, keyed, no-diagram) question in papers of this exam kind.

    Counts via a SQL aggregate (JOIN + GROUP BY), not by loading every paper's every question as
    a Python ORM object and checking eligible() on each one in a loop - confirmed live in
    production that doing it that way, across the whole bank (65 papers, 5,050+ questions),
    materialized enough objects to OOM-kill the single worker process. eligible_filter()
    (exams/store.py) is the exact same eligibility rule as eligible(), expressed as a filter
    instead of a per-object check, so this still has exactly one definition of "eligible" - it's
    just evaluated by the database instead of by Python."""
    rows = (
        db.query(EsslcePaper.subject, func.count(EsslceQuestion.id))
        .join(EsslceQuestion, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslcePaper.exam_kind == kind, eligible_filter())
        .group_by(EsslcePaper.subject)
        .all()
    )
    # A natural-science student never sees a social-only subject and vice versa - subject_visible()
    # (config/constants.py) is the one shared definition of "which subjects this stream may see",
    # also used by Practice's and Study Notes' own /subjects and by /v1/auth/me's subjects_selected
    # validation. Grades 9-10 (no stream yet) get every subject, same as today.
    return {
        "subjects": [{"subject": s, "questions": n} for s, n in sorted(rows) if subject_visible(s, user.stream)]
    }


@router.get("/papers")
def papers(
    subject: str,
    kind: ExamKind,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Papers of this subject and exam kind ready for a 'whole exam' attempt (>=1 eligible question) - same SQL-
    aggregate approach as /subjects above, for the same reason (avoids materializing every
    question of every paper in this subject just to count them)."""
    rows_q = (
        db.query(
            EsslcePaper.id,
            EsslcePaper.title,
            EsslcePaper.exam_kind,
            EsslcePaper.provider,
            EsslcePaper.subject,
            EsslcePaper.stream,
            EsslcePaper.year_ec,
            EsslcePaper.round,
            EsslcePaper.region,
            EsslcePaper.delivery_mode,
            EsslcePaper.duration_minutes,
            func.count(EsslceQuestion.id).label("ready_for_students"),
        )
        .join(EsslceQuestion, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslcePaper.subject == subject, eligible_filter())
        .filter(EsslcePaper.exam_kind == kind)
        .group_by(EsslcePaper.id)
        .order_by(EsslcePaper.year_ec, EsslcePaper.provider)
        .all()
    )
    rows = [
        {
            "id": r.id,
            "title": r.title,
            "exam_kind": r.exam_kind,
            "provider": r.provider,
            "subject": r.subject,
            "stream": r.stream,
            "year_ec": r.year_ec,
            "round": r.round,
            "region": r.region,
            "delivery_mode": r.delivery_mode,
            "duration_minutes": r.duration_minutes,
            "ready_for_students": r.ready_for_students,
        }
        for r in rows_q
    ]
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No exam papers ready for students in '{subject}' yet."
        )
    return {"subject": subject, "papers": rows}


class ExamCoverResponse(BaseModel):
    paper_id: int
    title: str
    exam_kind: str
    provider: str
    subject: str
    year_ec: int
    stream: str | None = None
    region: str | None = None
    round: str | None = None
    item_count: int
    sections: list[str]  # this paper's own section headings + directions, in item order, de-duplicated


@router.get("/papers/{paper_id}/cover", response_model=ExamCoverResponse)
def paper_cover(
    paper_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ExamCoverResponse:
    """What a mock-exam start page shows before the student begins: the paper's own identity and its
    own section directions, exactly as printed - never a fabricated booklet code or time limit (the
    source papers behind these questions leave those as unfilled placeholders, so there is no real
    value to show)."""
    paper = db.query(EsslcePaper).filter(EsslcePaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found.")
    questions = (
        db.query(EsslceQuestion)
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslceQuestion.paper_id == paper_id, eligible_filter())
        .order_by(EsslceQuestion.item_no)
        .all()
    )
    if not questions:
        raise HTTPException(status_code=404, detail="No eligible questions for this paper yet.")
    sections: list[str] = []
    seen: set[str] = set()
    for q in questions:
        if q.section and q.section not in seen:
            seen.add(q.section)
            sections.append(q.section)
    return ExamCoverResponse(
        paper_id=paper.id,
        title=paper.title,
        exam_kind=paper.exam_kind,
        provider=paper.provider,
        subject=paper.subject,
        year_ec=paper.year_ec,
        stream=paper.stream or None,
        region=paper.region or None,
        round=paper.round or None,
        item_count=len(questions),
        sections=sections,
    )


@router.get("/units")
def units(
    subject: str, kind: ExamKind, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Units with >=1 eligible question in this exam kind's papers, for a 'practice by unit' picker (pools across
    every year)."""
    return {"subject": subject, "units": eligible_units(db, subject, (kind,))}


@router.get("/skills")
def skills(
    subject: str, kind: ExamKind, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    """Skill strands (Grammar, Vocabulary, Reading Comprehension, ...) with >=1 eligible question, for
    subjects not organized by textbook topic (English, SAT) - empty for every other subject."""
    return {"subject": subject, "skills": eligible_skill_strands(db, subject, (kind,))}


@router.get("/progress", response_model=ProgressResponse)
def progress(
    subject: str, kind: ExamKind, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ProgressResponse:
    """Per-unit/per-skill accuracy from this student's OWN attempt history on this exam kind's papers, plus the
    single weakest area with enough attempts to be a real signal (not a guess from one lucky or unlucky question)."""
    data = student_progress(db, user.id, subject, (kind,))
    for row in data["units"] + data["skills"]:
        row["level"] = classify_level(row["accuracy"], row["attempted"], MIN_ATTEMPTS_FOR_SIGNAL)
    paper_ids = [
        p.id
        for p in db.query(EsslcePaper.id).filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind == kind).all()
    ]
    rows = (
        db.query(EsslceAttempt.created_at, EsslceAttempt.is_correct)
        .filter(EsslceAttempt.user_id == user.id, EsslceAttempt.paper_id.in_(paper_ids))
        .all()
        if paper_ids
        else []
    )
    return ProgressResponse(
        subject=subject, recommendation=recommend_focus(data), trend=daily_trend(rows), **data
    )


class DiagnosticRequest(BaseModel):
    subject: str = Field(..., min_length=1)
    kind: ExamKind
    stream: str | None = None
    count: int = Field(15, ge=5, le=30)


@router.post("/diagnostic", response_model=NextResponse)
def diagnostic(
    request: DiagnosticRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> NextResponse:
    """A fixed, one-shot baseline set - deliberately spread across units/skills (diagnostic_questions),
    not the mastery-ordered mixed pool /next uses for ongoing practice. Graded the same stateless way as
    every other question (mode='diagnostic' on /answer); the bot defers results to the end, same as exam
    mode, but spans every year's paper rather than one specific one."""
    rows = diagnostic_questions(db, request.subject, (request.kind,), request.count, request.stream)
    if not rows:
        raise HTTPException(
            status_code=404, detail=f"No {request.subject} questions are ready for a diagnostic yet."
        )
    return NextResponse(paper_id=None, questions=_build_outputs(db, rows))


class UnitInsightResponse(BaseModel):
    available: bool  # False when the unit has too few past questions to show a pattern
    question_count: int
    years_appeared: int
    total_years: int
    per_year: dict[int, int]  # year (E.C.) -> questions from this unit that year
    concepts: list[str] = []
    styles: list[str] = []
    tips: list[str] = []


@router.get(
    "/unit-insight", response_model=UnitInsightResponse, dependencies=[Depends(require_student_or_bot)]
)
def unit_insight(subject: str, unit: str, grade: int | None = None, db: Session = Depends(get_db)) -> UnitInsightResponse:
    """How a textbook unit is tested in past papers. The counts come straight from the exam bank;
    the summary is generated once per unit and shared (no free-action charge - it is the same for
    every student)."""
    stats = unit_exam_stats(db, subject, grade, unit)
    base = dict(
        question_count=len(stats["question_ids"]),
        years_appeared=stats["years_appeared"],
        total_years=stats["total_years"],
        per_year=stats["per_year"],
    )
    row = get_or_create_unit_insight(db, LLMClient(temperature=0, max_tokens=900), subject, grade, unit)
    if row is None:
        return UnitInsightResponse(available=False, **base)
    return UnitInsightResponse(available=True, concepts=row.concepts, styles=row.styles, tips=row.tips, **base)


@router.get("/review-count")
def review_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """How many questions are due for spaced review today, per exam kind and subject - for the dashboard card and
    the bot's practice menu, which link each row into its own section."""
    counts: dict = {}
    for key in review_due_ids(db, user.id).values():
        counts[key] = counts.get(key, 0) + 1
    return {
        "total": sum(counts.values()),
        "subjects": [{"kind": k, "subject": s, "due": n} for (k, s), n in sorted(counts.items())],
    }


@router.post("/next", response_model=NextResponse)
def next_questions(
    request: NextRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> NextResponse:
    if request.paper_id is not None:
        paper = db.get(EsslcePaper, request.paper_id)
        if paper is None or paper.subject != request.subject or paper.exam_kind != request.kind:
            raise HTTPException(status_code=404, detail="Paper not found for that subject.")
        rows = sorted((q for q in paper.questions if eligible(q)), key=lambda q: q.item_no)
        if not rows:
            raise HTTPException(
                status_code=404, detail="This paper has no questions ready for students yet."
            )
        return NextResponse(paper_id=paper.id, questions=_build_outputs(db, rows))

    # Lightweight candidate query - only the columns needed to filter/select, not full
    # EsslceQuestion ORM objects (stem/options/explanation and all). Confirmed live in
    # production that loading every eligible question of a subject as a full row, for this -
    # the single most frequently called endpoint in the app - took minutes or crashed the
    # single worker outright once a subject had hundreds of eligible questions.
    light_q = (
        db.query(
            EsslceQuestion.id,
            EsslceQuestion.passage_id,
            EsslceQuestion.part,
            EsslceQuestion.section,
        )
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslcePaper.subject == request.subject, EsslcePaper.exam_kind == request.kind, eligible_filter())
    )
    if request.stream:
        light_q = light_q.filter(EsslcePaper.stream == request.stream)
    candidates = light_q.all()
    if not candidates:
        return NextResponse(paper_id=None, questions=[])

    # computed once, before any filter below, so incorrect_only can use it alongside unit/skill
    ids = [r.id for r in candidates]
    last = {}
    for qid, ok, ts in (
        db.query(EsslceAttempt.question_id, EsslceAttempt.is_correct, EsslceAttempt.created_at)
        .filter(EsslceAttempt.user_id == user.id, EsslceAttempt.question_id.in_(ids))
        .order_by(EsslceAttempt.created_at)
    ):
        last[qid] = (ok, ts)  # ordered by time, so the latest attempt wins

    if request.unit is not None:
        # best_unit() needs each candidate's topic links - same lightweight stand-in pattern as
        # eligible_units() (exams/store.py): fetched only for the candidates actually in play,
        # not every question of the subject.
        links_by_qid: dict[int, list] = {}
        if request.subject not in ESSLCE_SKILL_STRAND_SUBJECTS:
            for qid, grade, unit, verified, score, rank in (
                db.query(
                    EsslceTopicLink.question_id,
                    EsslceTopicLink.grade,
                    EsslceTopicLink.unit,
                    EsslceTopicLink.verified,
                    EsslceTopicLink.score,
                    EsslceTopicLink.rank,
                )
                .filter(EsslceTopicLink.question_id.in_(ids))
                .all()
            ):
                links_by_qid.setdefault(qid, []).append(
                    SimpleNamespace(grade=grade, unit=unit, verified=verified, score=score, rank=rank)
                )

        def _best_unit_light(qid: int):
            links = links_by_qid.get(qid)
            if not links:
                return None
            links.sort(key=lambda l: (not l.verified, l.score if l.score is not None else 9.0, l.rank))
            return (links[0].grade, links[0].unit) if links[0].unit else None

        candidates = [
            r
            for r in candidates
            if (bu := _best_unit_light(r.id))
            and bu[1] == request.unit
            and (request.grade is None or bu[0] == request.grade)
        ]
    if request.skill is not None:
        candidates = [
            r
            for r in candidates
            if skill_strand(SimpleNamespace(passage_id=r.passage_id, part=r.part, section=r.section))
            == request.skill
        ]
    if request.incorrect_only:
        candidates = [r for r in candidates if r.id in last and not last[r.id][0]]
    if request.review_due:
        due = review_due_ids(db, user.id)
        candidates = [r for r in candidates if due.get(r.id) == (request.kind, request.subject)]
    if not candidates:
        return NextResponse(paper_id=None, questions=[])

    picked = pick_questions([{"id": r.id} for r in candidates], last, request.count)
    picked_ids = [c["id"] for c in picked]
    by_id = {
        q.id: q
        for q in db.query(EsslceQuestion).filter(EsslceQuestion.id.in_(picked_ids)).all()
    }
    return NextResponse(
        paper_id=None, questions=_build_outputs(db, [by_id[i] for i in picked_ids if i in by_id])
    )


@router.post("/answer", response_model=AnswerResponse)
def answer(
    request: AnswerRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> AnswerResponse:
    question = db.get(EsslceQuestion, request.question_id)
    if question is None or not eligible(question):
        raise HTTPException(status_code=404, detail="Question not found or no longer available.")

    is_correct = key_is_correct(question, request.chosen_index)
    db.add(
        EsslceAttempt(
            user_id=user.id,
            question_id=question.id,
            paper_id=question.paper_id,
            chosen_index=request.chosen_index,
            is_correct=is_correct,
            mode=request.mode,
        )
    )
    db.commit()

    image_b64 = None
    paper = db.get(EsslcePaper, question.paper_id)
    if paper.subject in CALCULATION_SUBJECTS and question.explanation:
        png = render_latex_png(question.explanation)
        if png:
            image_b64 = base64.b64encode(png).decode()

    return AnswerResponse(
        is_correct=is_correct,
        correct_indices=correct_indices(question),
        answer_note=answer_note(question),
        explanation=question.explanation,
        supporting_quote=question.supporting_quote,
        explanation_image_base64=image_b64,
        why_wrong=None if is_correct else as_response(
            note_for(question, question.stem, request.chosen_index), request.chosen_index
        ),
    )


@router.post("/why-wrong", response_model=WrongChoiceNote)
def why_wrong(
    request: WhyWrongRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> WrongChoiceNote:
    """Why the option this student picked looked right, and what is wrong with it. Stored on the
    question after the first request, so it is written once for everyone (explanations/wrong_choice.py).
    Only for an option the student actually picked and got wrong."""
    question = db.get(EsslceQuestion, request.question_id)
    if question is None or not eligible(question):
        raise HTTPException(status_code=404, detail="Question not found or no longer available.")
    picked = (
        db.query(EsslceAttempt.id)
        .filter(
            EsslceAttempt.user_id == user.id,
            EsslceAttempt.question_id == question.id,
            EsslceAttempt.chosen_index == request.chosen_index,
            EsslceAttempt.is_correct.is_(False),
        )
        .first()
    )
    if picked is None:
        raise HTTPException(status_code=404, detail="You have not picked that option for this question.")
    paper = db.get(EsslcePaper, question.paper_id)
    note = get_or_create_note(
        db, note_llm(), question, question.stem, request.chosen_index, esslce_context(question),
        calculation=paper.subject in CALCULATION_SUBJECTS,
    )
    if note is None:
        raise HTTPException(status_code=422, detail="Could not prepare this explanation right now. Try again later.")
    return as_response(note, request.chosen_index)


@router.post("/elaborate", response_model=ElaborateResponse)
def elaborate(
    request: ElaborateRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ElaborateResponse:
    """"I still don't get it, explain more" - cached per question (exams/store.get_or_create_elaboration),
    so only the first request for a given question ever makes a live LLM call."""
    question = db.get(EsslceQuestion, request.question_id)
    if question is None or not eligible(question):
        raise HTTPException(status_code=404, detail="Question not found or no longer available.")
    paper = db.get(EsslcePaper, question.paper_id)

    # Dedup key is the question itself - re-opening an elaboration already unlocked stays free.
    needs_charge = check_entitlement(db, user, "elaborate", str(request.question_id))

    row = get_or_create_elaboration(
        db, LLMClient(temperature=0, max_tokens=1500), _fresh_textbook_store(), paper, question
    )
    if row is None:
        raise HTTPException(
            status_code=422,
            detail="Could not generate a grounded explanation for this question. Try again later.",
        )

    if needs_charge:
        record_free_action(db, user, "elaborate", str(request.question_id))

    image_b64 = None
    if row.is_calculation:
        png = render_latex_png(row.content)
        if png:
            image_b64 = base64.b64encode(png).decode()

    return ElaborateResponse(
        content=row.content,
        is_calculation=row.is_calculation,
        content_image_base64=image_b64,
        citation=row.citation,
    )


class AskRequest(BaseModel):
    question_id: int
    message: str = Field(..., min_length=1, max_length=1000)
    history: list[dict] = Field(default_factory=list, max_length=20)  # [{"role": "user"|"assistant", "content": str}]


class AskResponse(BaseModel):
    reply: str
    reply_image_base64: str | None = None  # set only for a calculation-subject reply that rendered


@router.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> AskResponse:
    """Free-form follow-up chat about one specific question. Unlike /elaborate, this is NEVER cached - every
    call is a fresh LLM call, and grounding is prompt-level only (see ask_about_question), not independently
    quote-verified the way /answer and /elaborate's core claims are. Always ensures the same cached
    elaboration /elaborate would return exists first, so there is always at least that much real grounding
    context before the open-ended part of the conversation starts."""
    question = db.get(EsslceQuestion, request.question_id)
    if question is None or not eligible(question):
        raise HTTPException(status_code=404, detail="Question not found or no longer available.")
    paper = db.get(EsslcePaper, question.paper_id)

    # Every message is a genuinely new LLM call (never cached, per this endpoint's own docstring
    # above) - no resource_key dedup, every call consumes a free action when unsubscribed. This
    # is independent of /elaborate's own dedup even though both reuse get_or_create_elaboration
    # for grounding context below - they stay separately billable actions by design.
    needs_charge = check_entitlement(db, user, "ask", None)

    llm = LLMClient(temperature=0, max_tokens=1500)
    elaboration = get_or_create_elaboration(db, llm, _fresh_textbook_store(), paper, question)
    history = [
        {"role": h["role"], "content": h["content"]}
        for h in request.history
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str)
    ]
    reply = ask_about_question(llm, question, elaboration, history, request.message)
    if not reply:
        raise HTTPException(status_code=422, detail="Could not generate a reply. Try again.")

    if needs_charge:
        record_free_action(db, user, "ask", None)

    image_b64 = None
    if paper.subject in CALCULATION_SUBJECTS:
        png = render_latex_png(reply)
        if png:
            image_b64 = base64.b64encode(png).decode()

    return AskResponse(reply=reply, reply_image_base64=image_b64)


@router.post("/exam-summary", response_model=ExamSummaryResponse)
def exam_summary(
    request: ExamSummaryRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ExamSummaryResponse:
    """Reconstructed from EsslceAttempt alone, so a lost/restarted bot session doesn't lose the
    final score - the student's answers are already durably recorded by /answer as they go."""
    paper = db.get(EsslcePaper, request.paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    eligible_qs = {q.id: q for q in paper.questions if eligible(q)}
    if not eligible_qs:
        raise HTTPException(
            status_code=404, detail="This paper has no questions ready for students yet."
        )

    latest: dict[int, EsslceAttempt] = {}
    for a in (
        db.query(EsslceAttempt)
        .filter(EsslceAttempt.user_id == user.id, EsslceAttempt.paper_id == paper.id)
        .order_by(EsslceAttempt.created_at)
    ):
        latest[a.question_id] = a  # ordered by time, so the latest attempt wins

    results = []
    correct = 0
    for qid, q in sorted(eligible_qs.items(), key=lambda kv: kv[1].item_no):
        a = latest.get(qid)
        if a is None:
            continue
        correct += int(a.is_correct)
        results.append(
            ExamSummaryItem(
                item_no=q.item_no,
                question_id=qid,
                chosen_index=a.chosen_index,
                is_correct=a.is_correct,
                correct_indices=correct_indices(q),
                answer_note=answer_note(q),
            )
        )
    return ExamSummaryResponse(
        paper_id=paper.id,
        attempted=len(results),
        correct=correct,
        total_eligible=len(eligible_qs),
        results=results,
    )

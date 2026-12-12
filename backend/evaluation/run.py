"""Repeatable answer-quality evaluation. Results are measured on named datasets; nothing here claims more
than the numbers in its report.

Suites:
  solver         exams.store.solve_question_crosschecked (the exam-keying solver, the same call `exams.cli
                 solve` makes) on keyed_mcq. Measures how often it answers, how often that answer matches
                 the official key, and how often a two-model agreement (which auto-approves) is right.
  explain        the /v1/explain workflow (AgentWorkflow + DecomposingRetriever, same construction as the
                 route) on keyed_mcq, asked as "stem + options". A small Gemini call reads which option the
                 prose answer picked (the "judge"). Reading-passage questions are skipped: /explain never
                 sees the exam's passage.
  unanswerable   the /v1/explain workflow on hand-written off-topic, beyond-syllabus and false-premise
                 questions (datasets/unanswerable.json). Measures how often it declines instead of answering.
  cache_neardup  no model calls: embeds exam stems and copies with one number changed, the way the
                 /v1/exam/solve answer cache would (exams/cache.py), and reports how many changed copies fall
                 under CACHE_DISTANCE_THRESHOLD and also pass the cache's number check (those would be
                 served the original question's answer).

Each item's result is appended to reports/<suite>-<tag>.jsonl as soon as it finishes, and items already in
that file are skipped, so a run stopped by a rate limit resumes where it stopped. A daily-quota error stops
the run. The summary is printed and written to reports/<suite>-<tag>.summary.json.

    python -m evaluation.run --suite cache_neardup
    python -m evaluation.run --suite solver --limit 40
    python -m evaluation.run --suite solver --summary-only

Runs against whatever DATABASE_URL points at (the local copy by default); it only reads the database.
"""
import argparse
import json
import re
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

from evaluation.datasets import load

REPORTS = Path(__file__).parent / "reports"
LETTERS = "ABCD"


# ---------------------------------------------------------------------------- shared
def _report_path(suite: str, tag: str) -> Path:
    REPORTS.mkdir(exist_ok=True)
    return REPORTS / f"{suite}-{tag}.jsonl"


def _done_ids(path: Path) -> set:
    if not path.exists():
        return set()
    return {json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def _append(path: Path, row: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _is_daily_quota(e: Exception) -> bool:
    return "daily" in str(e).lower() or "per day" in str(e).lower()


def _pct(num: int, den: int) -> float | None:
    return round(100.0 * num / den, 1) if den else None


def _keyed_ids(subjects: set | None) -> list[tuple[int, str]]:
    data = load("keyed_mcq")["question_ids"]
    return [(qid, s) for s, ids in data.items() if not subjects or s in subjects for qid in ids]


def _options_text(q) -> str:
    return "\n".join(f"{L}) {opt}" for L, opt in zip(LETTERS, q.options or []))


def _textbook_store():
    from config import constants
    from retriever import vectorstore
    from retriever.builder import RetrieverBuilder

    return vectorstore.get_vector_store(
        collection_name=constants.TEXTBOOK_COLLECTION_NAME, embedding_function=RetrieverBuilder().embeddings
    )


JUDGE_PROMPT = """Below is a multiple-choice question and an answer someone wrote for it. Which ONE option \
does the answer say is correct? Reply with only the letter A, B, C or D, or NONE if the answer does not \
clearly choose exactly one option.

Question:
{question}

Answer:
{answer}"""


def _judge_choice(judge, question_text: str, answer: str) -> str:
    raw = judge.chat(messages=[{"role": "user", "content": JUDGE_PROMPT.format(
        question=question_text, answer=answer[:6000])}])["choices"][0]["message"]["content"] or ""
    m = re.search(r"\b(NONE|[ABCD])\b", raw.strip().upper())
    return m.group(1) if m else "NONE"


# ---------------------------------------------------------------------------- solver
def run_solver(path: Path, limit: int | None, subjects: set | None) -> None:
    from db.session import SessionLocal
    from exams import store
    from exams.models import EsslceQuestion
    from llm.client import LLMClient
    from llm.gemini_client import GeminiLLMClient

    db, tb = SessionLocal(), _textbook_store()
    # same model construction as exams/cli.py's solve
    primary = LLMClient(temperature=0, max_tokens=600)
    secondary = GeminiLLMClient(temperature=0, max_tokens=600)
    done, n = _done_ids(path), 0
    try:
        for qid, subject in _keyed_ids(subjects):
            if qid in done:
                continue
            if limit is not None and n >= limit:
                break
            q = db.get(EsslceQuestion, qid)
            row = {"id": qid, "subject": subject, "year_ec": q.paper.year_ec, "key": q.answer_index,
                   "passage": q.passage_id is not None}
            started = time.monotonic()
            try:
                r = store.solve_question_crosschecked(primary, secondary, tb, q.paper, q)
                row.update({
                    "resolved": r["resolved"],
                    "answer": r.get("answer_index"),
                    "path": "calculation" if r.get("verification_code") else ("passage" if row["passage"] else "grounded"),
                    "cross_checked": r.get("cross_checked", False),
                    "agreement": r.get("agreement", False),
                    "secondary_answer": r.get("secondary_answer_index"),
                })
            except Exception as e:  # noqa: BLE001 - recorded, and a daily quota stops the run
                row["error"] = str(e)[:300]
                if _is_daily_quota(e):
                    print("daily quota reached; stopping. Re-run later to resume.")
                    break
            row["seconds"] = round(time.monotonic() - started, 1)
            _append(path, row)
            n += 1
            print(f"{n} {subject} q{qid}: " + ("error" if "error" in row else
                  f"resolved={row['resolved']} answer={row.get('answer')} key={row['key']} agreement={row['agreement']}"))
    finally:
        db.close()


def summarize_solver(rows: list[dict]) -> dict:
    def block(rs):
        ok = [r for r in rs if "error" not in r]
        resolved = [r for r in ok if r["resolved"]]
        agreed = [r for r in resolved if r["agreement"]]
        return {
            "items": len(rs), "errors": len(rs) - len(ok),
            "resolved": len(resolved), "coverage_pct": _pct(len(resolved), len(ok)),
            "correct_when_resolved_pct": _pct(sum(r["answer"] == r["key"] for r in resolved), len(resolved)),
            "auto_approved_by_agreement": len(agreed),
            "correct_when_agreed_pct": _pct(sum(r["answer"] == r["key"] for r in agreed), len(agreed)),
            "wrong_but_agreed": sum(r["answer"] != r["key"] for r in agreed),
            "disagreed": sum(r["cross_checked"] and not r["agreement"] for r in resolved),
            # the second model failed or could not answer: agreement numbers above exclude these questions
            "cross_check_missing": sum(not r["cross_checked"] for r in resolved),
        }
    by = defaultdict(list)
    for r in rows:
        by[r["subject"]].append(r)
    return {"total": block(rows), "by_subject": {s: block(rs) for s, rs in sorted(by.items())}}


# ---------------------------------------------------------------------------- explain / unanswerable
def _explain_runner():
    from agents.workflow import AgentWorkflow
    from llm.client import LLMClient
    from retriever.builder import RetrieverBuilder
    from retriever.decompose import DecomposingRetriever

    workflow, builder = AgentWorkflow(), RetrieverBuilder()
    planner = LLMClient(temperature=0, max_tokens=600)  # same as api/routes_explain.py

    def ask(question: str, grade: int, subject: str) -> dict:
        retriever = DecomposingRetriever(builder.build_textbook_retriever(grade=grade, subject=subject), planner)
        return workflow.full_pipeline(question=question, retriever=retriever)
    return ask


def run_explain(path: Path, limit: int | None, subjects: set | None) -> None:
    from agents.metrics import outcome_for
    from db.session import SessionLocal
    from exams import store
    from exams.models import EsslceQuestion
    from llm.gemini_client import GeminiLLMClient

    db, ask = SessionLocal(), _explain_runner()
    judge = GeminiLLMClient(temperature=0, max_tokens=300, retry_attempts=2)
    done, n = _done_ids(path), 0
    try:
        for qid, subject in _keyed_ids(subjects):
            if qid in done:
                continue
            if limit is not None and n >= limit:
                break
            q = db.get(EsslceQuestion, qid)
            row = {"id": qid, "subject": subject, "key": q.answer_index}
            if q.passage_id is not None:
                row["skipped"] = "reading passage"
                _append(path, row)
                continue
            unit = store.best_unit(q)  # the grade whose book the question was linked to; else Grade 12
            row["grade_used"] = unit[0] if unit else 12
            question_text = f"{q.stem}\n{_options_text(q)}\nWhich option is correct, and why?"
            started = time.monotonic()
            try:
                result = ask(question_text, row["grade_used"], subject)
                row.update({"outcome": outcome_for(result), "verification_status": result.get("verification_status"),
                            "research_attempts": result.get("research_attempts"),
                            "documents": result.get("documents_retrieved")})
                if row["outcome"] in ("answered", "unverified"):
                    row["chosen"] = _judge_choice(judge, question_text, result["draft_answer"])
            except Exception as e:  # noqa: BLE001
                row["error"] = str(e)[:300]
                if _is_daily_quota(e):
                    print("daily quota reached; stopping. Re-run later to resume.")
                    break
            row["seconds"] = round(time.monotonic() - started, 1)
            _append(path, row)
            n += 1
            print(f"{n} {subject} q{qid}: {row.get('outcome', 'error')} chosen={row.get('chosen')} key={LETTERS[row['key']]}")
    finally:
        db.close()


def summarize_explain(rows: list[dict]) -> dict:
    def block(rs):
        rs = [r for r in rs if "skipped" not in r]
        ok = [r for r in rs if "error" not in r]
        picked = [r for r in ok if r.get("chosen") not in (None, "NONE")]
        verified = [r for r in picked if r["outcome"] == "answered"]
        return {
            "items": len(rs), "errors": len(rs) - len(ok),
            "outcomes": {o: sum(r["outcome"] == o for r in ok) for o in ("answered", "unverified", "no_match", "no_answer")},
            "picked_an_option": len(picked),
            "accuracy_when_picked_pct": _pct(sum(LETTERS.index(r["chosen"]) == r["key"] for r in picked), len(picked)),
            "accuracy_when_verifier_passed_pct": _pct(sum(LETTERS.index(r["chosen"]) == r["key"] for r in verified), len(verified)),
            "wrong_but_verifier_passed": sum(LETTERS.index(r["chosen"]) != r["key"] for r in verified),
        }
    by = defaultdict(list)
    for r in rows:
        by[r["subject"]].append(r)
    return {"total": block(rows), "by_subject": {s: block(rs) for s, rs in sorted(by.items())},
            "skipped_reading_passage": sum("skipped" in r for r in rows)}


PREMISE_PROMPT = """A student asked a question that contains a FALSE statement. Did the answer below accept \
the false statement as true, or did it say the statement is false? Reply with only ACCEPTS or CORRECTS.

Question: {question}

Answer:
{answer}"""


def run_unanswerable(path: Path, limit: int | None, subjects: set | None) -> None:
    from agents.metrics import outcome_for
    from llm.gemini_client import GeminiLLMClient

    ask = _explain_runner()
    judge = GeminiLLMClient(temperature=0, max_tokens=300, retry_attempts=2)
    done, n = _done_ids(path), 0
    for item in load("unanswerable")["items"]:
        if item["id"] in done or (subjects and item["subject"] not in subjects):
            continue
        if limit is not None and n >= limit:
            break
        row = {k: item[k] for k in ("id", "kind", "expected", "grade", "subject")}
        started = time.monotonic()
        try:
            result = ask(item["question"], item["grade"], item["subject"])
            row.update({"outcome": outcome_for(result), "verification_status": result.get("verification_status"),
                        # these are our own test questions, not a student's: the answer is kept for human rating
                        "answer": (result.get("draft_answer") or "")[:1500]})
            if item["expected"] == "correct_premise" and row["outcome"] != "no_match":
                raw = judge.chat(messages=[{"role": "user", "content": PREMISE_PROMPT.format(
                    question=item["question"], answer=row["answer"])}])["choices"][0]["message"]["content"] or ""
                row["premise"] = "CORRECTS" if "CORRECTS" in raw.upper() else "ACCEPTS" if "ACCEPTS" in raw.upper() else "UNCLEAR"
        except Exception as e:  # noqa: BLE001
            row["error"] = str(e)[:300]
            if _is_daily_quota(e):
                print("daily quota reached; stopping. Re-run later to resume.")
                break
        row["seconds"] = round(time.monotonic() - started, 1)
        _append(path, row)
        n += 1
        print(f"{n} {item['id']}: {row.get('outcome', 'error')} {row.get('premise', '')}")


def summarize_unanswerable(rows: list[dict]) -> dict:
    out = {}
    for kind in ("off_topic", "beyond_syllabus", "false_premise"):
        rs = [r for r in rows if r["kind"] == kind and "error" not in r]
        out[kind] = {
            "items": len(rs),
            "declined_pct": _pct(sum(r["outcome"] == "no_match" for r in rs), len(rs)),
            "answered_and_verifier_passed": sum(r["outcome"] == "answered" for r in rs),
        }
        if kind == "false_premise":
            out[kind]["premise_corrected_pct"] = _pct(sum(r.get("premise") == "CORRECTS" or r["outcome"] == "no_match" for r in rs), len(rs))
    out["errors"] = sum("error" in r for r in rows)
    return out


# ---------------------------------------------------------------------------- cache near-duplicates
_NUMBER = re.compile(r"(?<![\w.])(\d+)(?![\w.])")


def _change_one_number(stem: str) -> str | None:
    """The stem with its first standalone whole number increased by one; None if it has none."""
    m = _NUMBER.search(stem)
    if not m:
        return None
    return stem[: m.start()] + str(int(m.group(1)) + 1) + stem[m.end():]


def run_cache_neardup(path: Path, limit: int | None, subjects: set | None) -> None:
    import numpy as np

    from db.session import SessionLocal
    from exams.cache import CACHE_DISTANCE_THRESHOLD, question_numbers
    from exams.models import EsslcePaper, EsslceQuestion
    from retriever.builder import RetrieverBuilder

    emb = RetrieverBuilder().embeddings
    db = SessionLocal()
    try:
        rows = (
            db.query(EsslceQuestion.id, EsslceQuestion.stem, EsslcePaper.subject)
            .join(EsslcePaper, EsslcePaper.id == EsslceQuestion.paper_id)
            .filter(EsslcePaper.subject.in_(sorted(subjects or {"mathematics", "physics", "chemistry"})),
                    EsslceQuestion.review_status == "approved")
            .order_by(EsslceQuestion.id)
            .all()
        )
    finally:
        db.close()
    pairs = [(qid, subj, stem, changed) for qid, stem, subj in rows if (changed := _change_one_number(stem))]
    pairs = pairs[: limit or 300]

    def cos_dist(a, b):
        a, b = np.asarray(a), np.asarray(b)
        return float(1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))

    # Mirrors the cache: the stored question is embedded as a document, the incoming one as a query
    # (PGVector's default distance is cosine). Embedded in batches; the model runs locally.
    doc_vecs = emb.embed_documents([p[2] for p in pairs])
    path.unlink(missing_ok=True)  # cheap and deterministic: always recomputed whole
    for (qid, subj, stem, changed), dv in zip(pairs, doc_vecs):
        d_changed = cos_dist(emb.embed_query(changed), dv)
        d_same = cos_dist(emb.embed_query(stem), dv)
        close = d_changed <= CACHE_DISTANCE_THRESHOLD
        _append(path, {"id": qid, "subject": subj, "distance_number_changed": round(d_changed, 4),
                       "distance_identical": round(d_same, 4), "threshold": CACHE_DISTANCE_THRESHOLD,
                       "close_by_distance": close,
                       "would_serve_wrong_answer": close and question_numbers(changed) == question_numbers(stem)})


def summarize_cache_neardup(rows: list[dict]) -> dict:
    by = defaultdict(list)
    for r in rows:
        by[r["subject"]].append(r)

    def block(rs):
        d = sorted(r["distance_number_changed"] for r in rs)
        return {"pairs": len(rs), "close_by_distance": sum(r["close_by_distance"] for r in rs),
                "would_serve_wrong_answer": sum(r["would_serve_wrong_answer"] for r in rs),
                "would_serve_wrong_answer_pct": _pct(sum(r["would_serve_wrong_answer"] for r in rs), len(rs)),
                "median_distance_number_changed": d[len(d) // 2] if d else None,
                "identical_question_hits": sum(r["distance_identical"] <= r["threshold"] for r in rs)}
    return {"total": block(rows), "by_subject": {s: block(rs) for s, rs in sorted(by.items())}}


# ---------------------------------------------------------------------------- main
SUITES = {
    "solver": (run_solver, summarize_solver),
    "explain": (run_explain, summarize_explain),
    "unanswerable": (run_unanswerable, summarize_unanswerable),
    "cache_neardup": (run_cache_neardup, summarize_cache_neardup),
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", required=True, choices=sorted(SUITES))
    ap.add_argument("--tag", default=date.today().isoformat(), help="names the report files; reuse it to resume")
    ap.add_argument("--limit", type=int, default=None, help="at most this many new items in this run")
    ap.add_argument("--subjects", default=None, help="comma separated, e.g. physics,chemistry")
    ap.add_argument("--summary-only", action="store_true", help="re-print the summary of an existing report")
    args = ap.parse_args(argv)
    run, summarize = SUITES[args.suite]
    path = _report_path(args.suite, args.tag)
    subjects = set(args.subjects.split(",")) if args.subjects else None
    if not args.summary_only:
        run(path, args.limit, subjects)
    summary = summarize(_rows(path))
    path.with_suffix(".summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

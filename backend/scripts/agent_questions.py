"""
Fill the textbook question bank with agents instead of model API calls. The agents write and check the questions;
this script gives them the passages and applies exactly the checks scripts/generate_questions.py applies
(practice/generator.py: screen_candidates, then accept_solved), so a question from an agent meets the same rules.

One folder per textbook under the run folder (WORK below), holding:
    passages.json   written by `export`: the textbook passages to write questions about, each with an id
    WRITER.md       written by `export`: the rules for the writer agent (the same rules the model is given)
    questions*.json written by the WRITER agent: {"<passage id>": [question, ...]}; a large book may be split over
                    questions_1.json, questions_2.json, ... (merged here)
    to_check.json   written by `screen`: each passage with its questions, without answers, for the checker
    screened.json   written by `screen`: the same questions with their answers (the checker must not read it)
    CHECKER.md      written by `screen`: the rules for the checker agent
    answers*.json   written by the CHECKER agent: {"<passage id>": [{"working": "...", "answer": 2}, ...]}; may be
                    split over answers_1.json, answers_2.json, ... the same way

Three kinds of question (practice/validate.py VALID_KINDS): `--kind concept` (default) asks what the textbook states;
`--kind problem` asks students to calculate or apply a rule, for Mathematics, Physics and Chemistry; `--kind
application` asks students to use what the textbook teaches in a new situation, cause, comparison or set of
statements, for the other exam subjects. Problem and application runs get real national exam questions of the
subject as the standard to match (question and options only) and are refused when too many questions are only
recall. A problem run also gets windows of consecutive pages and a run of each problem's verification code in
`screen`. Keep each kind in its own run folder.

Steps (run from backend/ with the venv active):
    python scripts/agent_questions.py export WORK --grade 12 --per-unit 6 [--kind problem|application]
    (writer agents: one per textbook folder, writing questions.json)
    python scripts/agent_questions.py screen WORK
    (checker agents: a different agent per folder, writing answers.json from to_check.json only)
    python scripts/agent_questions.py import WORK                                   # local database
    python scripts/agent_questions.py import WORK --target-env .env.production --apply

`import` finds each textbook in the target database by grade and subject, so the local and production textbook ids
do not need to match. Without --apply on a target env file it only reports what it would add. It only adds
questions; a question already in the bank (same content) is skipped. The env file's values are never printed.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from practice.validate import EXAM_STANDARD_KINDS, VALID_KINDS  # noqa: E402

PER_PASSAGE = 3  # questions written per passage, as in generate_questions.py's default
EXAM_EXAMPLES = 8  # real national exam questions shown to a problem writer as the standard to match
# a problem run is refused when more than this share of its questions only asks to recall a fact (the checker's level)
MAX_RECALL_SHARE = 0.2


def _folder(grade: int, subject: str) -> str:
    return f"grade{grade}_{subject}"


def _read(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _merged(folder: Path, prefix: str):
    """questions.json, or questions_1.json + questions_2.json + ... merged into one {passage id: list}; None if none."""
    parts = sorted(folder.glob(f"{prefix}*.json"))
    if not parts:
        return None
    merged: dict = {}
    for part in parts:
        merged.update(_read(part) or {})
    return merged


def writer_rules(kind: str, examples: list[dict] | None = None) -> str:
    from practice.generator import WRITER_PROMPTS

    rules = WRITER_PROMPTS[kind].split("PASSAGE:")[0].format(n=PER_PASSAGE)
    fields = {"problem": '"verification_code": "...", "difficulty": "hard"', "application": '"difficulty": "hard"',
              "concept": '"difficulty": "easy"'}[kind]
    standard = ""
    if examples:
        listing = "\n\n".join(
            f"{i + 1}. {e['stem']}\n" + "\n".join(f"   ({letter}) {o}" for letter, o in zip("ABCD", e["options"]))
            for i, e in enumerate(examples)
        )
        standard = f"""
## The national exam standard

These are real ESSLCE questions in this subject. Match their level, length and style, not their topics or numbers.
Do not copy or reword them: every question you write must be new and must use what the passage teaches.

{listing}
"""
    return f"""# Writer instructions

Read `passages.json` in this folder. For EVERY passage in it, write {PER_PASSAGE} questions following the rules
below, using that passage only. Save them in `questions.json` in this folder, as one JSON object that maps each
passage's "id" to its list of questions. For a long book, save in parts instead (`questions_1.json`,
`questions_2.json`, ...), each a JSON object of the same shape covering different passages:

    {{"<passage id>": [{{"kind": "{kind}", "question": "...", "options": ["...", "...", "...", "..."], "answer_index": 0,
                      "explanation": "...", "supporting_quote": "...", {fields}}}, ...], ...}}

If a passage is not real lesson text (a list of headings, a table of numbers, text too garbled to read), give it an
empty list. Vary which position holds the correct option. The quote is checked word for word against the passage
by a script, so copy it exactly. Use the full passage ids exactly as given. Do not read or write any other file.

## The rules

{rules}{standard}"""


def checker_rules() -> str:
    from practice.generator import SOLVE_PROMPT

    rules = SOLVE_PROMPT.split("PASSAGE:")[0]
    return f"""# Checker instructions

Read ONLY `to_check.json` in this folder. Do not open screened.json, questions.json or any other file: they hold the
answers, and the check is worth nothing if you see them.

For each passage in it, answer each of its questions using that passage's "text", following the rules below. Each
question has a "kind": "concept", "problem" or "application". Save the answers in `answers.json` in this folder (or in parts,
`answers_1.json`, `answers_2.json`, ..., for many passages), as one JSON object mapping each passage id to a list with
one answer per question, in the same order:

    {{"<passage id>": [{{"working": "...", "answer": 2, "level": "one_step"}}, ...], ...}}

"working" is your own work for THAT question: for a concept question 1 to 3 sentences naming what the passage says
that settles it; for a problem your own step-by-step calculation with its numbers; for an application question 2 to
4 sentences naming the principle from the passage and how it settles the question. A reused or generic reason
("The passage states this directly.") makes the whole file be refused. "answer" is the number (0-3) of the correct
option, or -1 when a concept or application question is not settled by the passage, or a question is unclear, has no
correct option or has more than one. Be strict: give -1 rather than guess. "level" is "recall", "one_step" or "multi_step", judged
honestly from what the question asks of a student: it sets the stored difficulty. Work out each problem yourself;
do not write a script that fills in the answers.

## The rules

{rules}"""


def exam_examples(db, subject: str, n: int, seed: str, numeric: bool) -> list[dict]:
    """n real national exam (ESSLCE, exam_kind "national") questions of the subject with no diagram (numeric: only
    those whose stem has a number, the standard for problem writers): their stems and
    options only, never an answer (2013 EC and later answers are AI-derived). The examples set the standard a problem
    writer matches; the exam questions themselves stay in the exams system (backend/exams/)."""
    import random

    from exams.models import EsslcePaper, EsslceQuestion

    rows = (
        db.query(EsslceQuestion.stem, EsslceQuestion.options)
        .join(EsslcePaper, EsslcePaper.id == EsslceQuestion.paper_id)
        .filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind == "national",
                EsslceQuestion.has_diagram.is_(False))
        .all()
    )
    usable = [{"stem": stem.strip(), "options": list(options)} for stem, options in rows
              if isinstance(options, list) and len(options) == 4 and (not numeric or re.search(r"\d", stem))
              and 30 <= len(stem) <= 400]
    random.Random(seed).shuffle(usable)
    return usable[:n]


def cmd_export(args) -> None:
    from config import constants
    from db.models import Textbook
    from db.session import SessionLocal
    from generate_questions import load_passages, passage_key, plan_passages
    from retriever import vectorstore
    from retriever.builder import RetrieverBuilder

    db = SessionLocal()
    books = db.query(Textbook)
    if args.grade is not None:
        books = books.filter(Textbook.grade == args.grade)
    if args.subject:
        books = books.filter(Textbook.subject == args.subject.strip().lower())
    books = books.order_by(Textbook.grade, Textbook.subject).all()
    if not books:
        sys.exit("No textbook matches --grade/--subject.")
    vs = vectorstore.get_vector_store(
        collection_name=constants.TEXTBOOK_COLLECTION_NAME, embedding_function=RetrieverBuilder().embeddings
    )
    problems = args.kind == "problem"
    for book in books:
        chosen = plan_passages(load_passages(db, vs, book, problems), {}, args.per_unit)
        out = args.work / _folder(book.grade, book.subject)
        out.mkdir(parents=True, exist_ok=True)
        _write(out / "passages.json", {
            "grade": book.grade, "subject": book.subject, "title": book.title, "kind": args.kind,
            "passages": [{"id": passage_key(p), **p} for p in chosen],
        })
        examples = (exam_examples(db, book.subject, EXAM_EXAMPLES, out.name, numeric=problems)
                    if args.kind in EXAM_STANDARD_KINDS else None)
        (out / "WRITER.md").write_text(writer_rules(args.kind, examples), encoding="utf-8")
        units = len({p["unit"] for p in chosen})
        print(f"{out.name}: {len(chosen)} passages from {units} units")
    db.close()


def _books(work: Path, only=None):
    """Each textbook folder with its passages; only: folder names to limit to (others may still be written)."""
    for folder in sorted(p for p in work.iterdir() if (p / "passages.json").exists()):
        if only and folder.name not in only:
            continue
        yield folder, _read(folder / "passages.json")


def cmd_screen(args) -> None:
    from practice.generator import Rejections, screen_candidates
    from practice.validate import dup_key

    for folder, book in _books(args.work, args.only):
        written = _merged(folder, "questions")
        if written is None:
            print(f"{folder.name}: no questions.json yet")
            continue
        reject, existing = Rejections(), []
        to_check, screened = {}, {}
        for p in book["passages"]:
            raw = written.get(p["id"]) or []
            candidates = screen_candidates(raw if isinstance(raw, list) else [], p["text"], PER_PASSAGE, existing, reject)
            if candidates:
                screened[p["id"]] = candidates
                to_check[p["id"]] = {"text": p["text"], "questions": [
                    {"kind": q["kind"], "question": q["question"], "options": q["options"]} for q in candidates
                ]}
                existing += [dup_key(q["question"], q["options"], q["answer_index"]) for q in candidates]
        _write(folder / "to_check.json", to_check)
        _write(folder / "screened.json", screened)
        (folder / "CHECKER.md").write_text(checker_rules(), encoding="utf-8")
        n = sum(len(v) for v in screened.values())
        print(f"{folder.name}: {n} questions passed screening; dropped {dict(reject.counts)}")


def _answers(raw) -> list:
    from practice.generator import solver_answer

    return [solver_answer(item) for item in (raw if isinstance(raw, list) else [])]


def checked_one_by_one(answered: dict) -> bool:
    """Whether the checker worked through each question. One checker answered 75 questions in 18 seconds with the
    same sentence ("The passage states this directly.") as every reason; that is not a blind check, so a book whose
    reasons are missing or mostly repeated is refused."""
    reasons = [a.get("working") for answers in answered.values() if isinstance(answers, list)
               for a in answers if isinstance(a, dict)]
    filled = [r.strip() for r in reasons if isinstance(r, str) and len(r.strip()) >= 15]
    return bool(reasons) and len(filled) == len(reasons) and len(set(filled)) >= 0.9 * len(filled)


def too_easy_reason(kind: str, accepted: dict) -> str | None:
    """Why an exam-standard (problem or application) run is refused as too easy, or None. Writers drift toward
    questions that only ask to recall a fact, so the blind checker's level labels decide: at most MAX_RECALL_SHARE of
    such a run may be "recall"."""
    levels = [q["level"] for questions in accepted.values() for q in questions]
    recall = levels.count("recall") / len(levels) if levels else 0.0
    if kind in EXAM_STANDARD_KINDS and recall > MAX_RECALL_SHARE:
        return (f"{recall:.0%} of the questions only ask to recall a fact (at most {MAX_RECALL_SHARE:.0%}); "
                "write harder questions and check again")
    return None


def cmd_import(args) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from db.models import Textbook
    from db.models_practice import QuizQuestion
    from practice.generator import Rejections, accept_solved
    from practice.validate import dup_key, is_duplicate

    if args.target_env:
        from dotenv import dotenv_values

        url = dotenv_values(args.target_env).get("DATABASE_URL")
        if not url:
            sys.exit(f"DATABASE_URL is not set in {args.target_env}")
        options = {} if args.apply else {"execution_options": {"postgresql_readonly": True}}
        db = sessionmaker(bind=create_engine(url, pool_pre_ping=True, **options))()
        write = args.apply
    else:
        from db.session import SessionLocal

        db, write = SessionLocal(), True
    where = "production" if args.target_env and re.search(r"prod", args.target_env) else (args.target_env or "local")

    total = 0
    for folder, book in _books(args.work, args.only):
        screened, answered = _read(folder / "screened.json"), _merged(folder, "answers")
        if screened is None or answered is None:
            print(f"{folder.name}: not screened or not checked yet")
            continue
        if not checked_one_by_one(answered):
            print(f"{folder.name}: the checker did not give a reason for each question; run the check again")
            continue
        textbook = db.query(Textbook).filter(Textbook.grade == book["grade"], Textbook.subject == book["subject"]).first()
        if textbook is None:
            print(f"{folder.name}: no grade {book['grade']} {book['subject']} textbook in the {where} database")
            continue
        existing = [dup_key(q.question, q.options, q.answer_index)
                    for q in db.query(QuizQuestion).filter(QuizQuestion.textbook_id == textbook.id)]
        known = {h for (h,) in db.query(QuizQuestion.content_hash).filter(QuizQuestion.textbook_id == textbook.id)}
        rejected_log: list = []
        reject, added = Rejections(rejected_log), 0
        by_id = {p["id"]: p for p in book["passages"]}
        accepted = {pid: accept_solved(candidates, _answers(answered.get(pid)), reject)
                    for pid, candidates in screened.items()}
        too_easy = too_easy_reason(book["kind"], accepted)
        if too_easy:
            print(f"{folder.name}: refused, {too_easy}")
            continue
        for pid, questions in accepted.items():
            p = by_id[pid]
            for q in questions:
                if q["content_hash"] in known or is_duplicate(q["question"], q["options"][q["answer_index"]], existing):
                    reject("already in the bank", q)
                    continue
                known.add(q["content_hash"])
                existing.append(dup_key(q["question"], q["options"], q["answer_index"]))
                added += 1
                if write:
                    db.add(QuizQuestion(
                        textbook_id=textbook.id, grade=book["grade"], subject=book["subject"],
                        unit_or_chapter=p["unit"], section=p["section"], page_start=p["page_start"],
                        page_end=p["page_end"], question=q["question"], options=q["options"],
                        answer_index=q["answer_index"], explanation=q["explanation"],
                        supporting_quote=q["supporting_quote"], kind=q["kind"],
                        verification_code=q["verification_code"], difficulty=q["difficulty"], status="active",
                        source_vector_ids=p["vector_ids"], content_hash=q["content_hash"],
                    ))
        if write:
            db.commit()
        _write(folder / f"rejected_{where}.json", rejected_log)
        total += added
        verb = "added" if write else "would add"
        print(f"{folder.name}: {verb} {added} questions to the {where} database; dropped {dict(reject.counts)}")
    db.close()
    print(f"\nTotal {'added' if write else 'that would be added'}: {total}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="write each textbook's passages and the writer instructions")
    e.add_argument("work", type=Path)
    e.add_argument("--grade", type=int)
    e.add_argument("--subject")
    e.add_argument("--per-unit", type=int, default=6, help="passages per unit, spread over the unit (default 6)")
    e.add_argument("--kind", choices=VALID_KINDS, default="concept",
                   help="problem: calculations with checked code; application: exam-style use of what the textbook teaches "
                        "(default concept)")
    s = sub.add_parser("screen", help="check the written questions and prepare the checker's file")
    s.add_argument("work", type=Path)
    s.add_argument("--only", action="append", help="this textbook folder only, e.g. grade12_biology; may be repeated")
    i = sub.add_parser("import", help="keep the questions the checker agreed with and save them")
    i.add_argument("work", type=Path)
    i.add_argument("--only", action="append", help="this textbook folder only; may be repeated")
    i.add_argument("--target-env", help="env file of another database, e.g. .env.production (default: local)")
    i.add_argument("--apply", action="store_true", help="with --target-env: write; without it only report")
    args = ap.parse_args()
    {"export": cmd_export, "screen": cmd_screen, "import": cmd_import}[args.cmd](args)


if __name__ == "__main__":
    main()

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
    answers*.json   written by the CHECKER agent: {"<passage id>": [{"reasoning": "...", "answer": 2}, ...]}; may be
                    split over answers_1.json, answers_2.json, ... the same way

Steps (run from backend/ with the venv active):
    python scripts/agent_questions.py export WORK --grade 12 --per-unit 6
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

PER_PASSAGE = 3  # questions written per passage, as in generate_questions.py's default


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


def writer_rules() -> str:
    from practice.generator import GENERATE_PROMPT

    rules = GENERATE_PROMPT.split("PASSAGE:")[0].format(n=PER_PASSAGE)
    return f"""# Writer instructions

Read `passages.json` in this folder. For EVERY passage in it, write {PER_PASSAGE} questions following the rules
below, using that passage only. Save them in `questions.json` in this folder, as one JSON object that maps each
passage's "id" to its list of questions. For a long book, save in parts instead (`questions_1.json`,
`questions_2.json`, ...), each a JSON object of the same shape covering different passages:

    {{"<passage id>": [{{"question": "...", "options": ["...", "...", "...", "..."], "answer_index": 0,
                      "explanation": "...", "supporting_quote": "...", "difficulty": "easy"}}, ...], ...}}

If a passage is not real lesson text (a list of headings, a table of numbers, text too garbled to read), give it an
empty list. Vary which position holds the correct option. The quote is checked word for word against the passage
by a script, so copy it exactly. Do not read or write any other file.

## The rules

{rules}"""


def checker_rules() -> str:
    from practice.generator import SOLVE_PROMPT

    rules = SOLVE_PROMPT.split("PASSAGE:")[0]
    return f"""# Checker instructions

Read ONLY `to_check.json` in this folder. Do not open screened.json, questions.json or any other file: they hold the
answers, and the check is worth nothing if you see them.

For each passage in it, answer each of its questions using only that passage's "text", following the rules below.
Save the answers in `answers.json` in this folder (or in parts, `answers_1.json`, `answers_2.json`, ..., for many
passages), as one JSON object mapping each passage id to a list with one answer per question, in the same order:

    {{"<passage id>": [{{"reasoning": "...", "answer": 2}}, ...], ...}}

"reasoning" is your own 1 to 3 sentences for THAT question, naming what the passage says that settles it. A reused or
generic reason ("The passage states this directly.") makes the whole file be refused. "answer" is the number (0-3) of the option the passage supports, or -1 when the passage does not settle it. Be
strict: give -1 rather than guess from your own knowledge.

## The rules

{rules}"""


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
    for book in books:
        chosen = plan_passages(load_passages(db, vs, book), {}, args.per_unit)
        out = args.work / _folder(book.grade, book.subject)
        out.mkdir(parents=True, exist_ok=True)
        _write(out / "passages.json", {
            "grade": book.grade, "subject": book.subject, "title": book.title,
            "passages": [{"id": passage_key(p), **p} for p in chosen],
        })
        (out / "WRITER.md").write_text(writer_rules(), encoding="utf-8")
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
                    {"question": q["question"], "options": q["options"]} for q in candidates
                ]}
                existing += [dup_key(q["question"], q["options"], q["answer_index"]) for q in candidates]
        _write(folder / "to_check.json", to_check)
        _write(folder / "screened.json", screened)
        (folder / "CHECKER.md").write_text(checker_rules(), encoding="utf-8")
        n = sum(len(v) for v in screened.values())
        print(f"{folder.name}: {n} questions passed screening; dropped {dict(reject.counts)}")


def _answers(raw) -> list:
    out = []
    for item in raw if isinstance(raw, list) else []:
        answer = item.get("answer") if isinstance(item, dict) else None
        reasoning = item.get("reasoning") if isinstance(item, dict) else ""
        valid = isinstance(answer, int) and not isinstance(answer, bool) and -1 <= answer <= 3
        out.append((answer, reasoning if isinstance(reasoning, str) else "") if valid else None)
    return out


def checked_one_by_one(answered: dict) -> bool:
    """Whether the checker reasoned about each question. One checker answered 75 questions in 18 seconds with the
    same sentence ("The passage states this directly.") as every reason; that is not a blind check, so a book whose
    reasons are missing or mostly repeated is refused."""
    reasons = [a.get("reasoning") for answers in answered.values() if isinstance(answers, list)
               for a in answers if isinstance(a, dict)]
    filled = [r.strip() for r in reasons if isinstance(r, str) and len(r.strip()) >= 15]
    return bool(reasons) and len(filled) == len(reasons) and len(set(filled)) >= 0.9 * len(filled)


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
        for pid, candidates in screened.items():
            p = by_id[pid]
            for q in accept_solved(candidates, _answers(answered.get(pid)), reject):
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
                        supporting_quote=q["supporting_quote"], difficulty=q["difficulty"], status="active",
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

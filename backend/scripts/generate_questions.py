"""
Fill the question bank from the ingested textbooks. Slow on purpose (model
calls, rate limits): run it overnight, then look at the results.

    python scripts/generate_questions.py --dry-run sample.jsonl --grade 9 --subject chemistry --limit 3
    python scripts/generate_questions.py                              # every unit of every book
    python scripts/generate_questions.py --grade 12 --subject biology  # one book
    python scripts/generate_questions.py --subject physics --unit "Unit 4"

--grade, --subject  only these books (both optional; leave both out for every book)
--unit TEXT      only units whose name contains TEXT
--per-unit N     textbook passages used per unit, spread from the unit's start to its end (default 4);
                 a passage gives up to --per-passage questions, so a unit gets about N x K at most
--per-passage K  questions requested per passage (default 3)
--limit N        stop after N passages in total (try 3 with --dry-run first and read the output)
--status         'active' (served to students) or 'needs_review' (hidden until you approve)
--dry-run FILE   write the kept questions, with the checker's reasoning, to FILE (one JSON per
                 line) instead of the database; nothing is saved and nothing is marked done
--pause SECONDS  wait between passages; the free Groq tier needs about 15 or more

A question is kept only if a second, different model answers it from the passage alone, without
seeing the answer key, and picks the same option (practice/generator.py). Each kept question has
a worked explanation of 3 to 5 sentences and a quote from the book that proves the answer.

It remembers finished passages in practice_progress.json, so you can stop and resume, and a
second run with a higher --per-unit adds passages to every unit without repeating done ones.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import warnings
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
warnings.filterwarnings("ignore")

PROGRESS_FILE = "practice_progress.json"
REJECTED_FILE = "practice_rejected.jsonl"   # every rejected question + why, one JSON per line
SKIP_START = re.compile(
    r"^\s*(Exercise|Activity|Self[- ]?Assessment|Review|Unit Outcomes|Unit Summary|Key Terms|"
    r"Learning competencies|Part [IVX]+|PART [IVX]+|Glossary|Contents|Table of Contents)",
    re.I,
)
# Only lesson text filed under a real unit or chapter. Front matter has its own "unit" names ("Contents", the book's
# title, "Introduction"), and those pieces do not start with a word SKIP_START knows: Grade 12 Biology's contents
# page was turned into questions such as "Which subsection addresses the reproductive methods of DACTCLIA?".
REAL_UNIT = re.compile(r"^\s*(Unit|Chapter)\s*\d", re.I)
# Text read badly from the scan: contents-page dot leaders ("Bacteria ........ 53") and one letter repeated
# ("cccccnnnnn"). Mixed-case words are not a sign of it, since chemical formulas (PCl5, HCl) look the same.
GARBLED = re.compile(r"\.{5,}|([A-Za-z])\1{4,}")
MIN_WORDS, MAX_CHARS = 40, 1600
# Problem questions (practice/generator.py PROBLEM_PROMPT) are written from a window of consecutive pages of one unit,
# so a problem can combine two ideas, and from formula-heavy pages, whose many digits and symbols leave fewer letters
# (at 0.6, 36% of Mathematics pages were dropped; at 0.35, 8%).
PROBLEM_MAX_CHARS, PROBLEM_MIN_LETTERS, MIN_LETTERS = 3200, 0.35, 0.6


def usable(text: str, min_letters: float = MIN_LETTERS) -> bool:
    """Skip exercises, outlines, key-term lists, number-heavy table dumps and garbled scan text."""
    if SKIP_START.match(text) or GARBLED.search(text) or len(text.split()) < 20:
        return False
    letters = sum(c.isalpha() for c in text)
    return letters / max(len(text), 1) >= min_letters


def build_passages(rows, problems: bool = False):
    """rows: [(unit, section, page_start, page_end, vector_id, text)] -> passages.
    Chunks from the same unit and page are joined (up to MAX_CHARS). For problem questions, consecutive pages of the
    same unit are joined (up to PROBLEM_MAX_CHARS) and formula-heavy pages are kept."""
    min_letters, max_chars = (PROBLEM_MIN_LETTERS, PROBLEM_MAX_CHARS) if problems else (MIN_LETTERS, MAX_CHARS)
    groups = defaultdict(list)
    for unit, section, p0, p1, vid, text in rows:
        if REAL_UNIT.match(unit or "") and usable(text, min_letters):
            groups[(unit, None if problems else p0)].append((section, p0, p1, vid, text))
    passages = []
    for (unit, _), items in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), kv[0][1] or 0)):
        items.sort(key=lambda x: (x[1] is None, x[1] or 0))
        current, size = [], 0
        for item in items + [None]:
            if item is None or (current and size + len(item[4]) > max_chars):
                if current and sum(len(x[4].split()) for x in current) >= MIN_WORDS:
                    passages.append({
                        "unit": unit,
                        "section": current[0][0],
                        "page_start": min(x[1] for x in current if x[1] is not None) if any(x[1] is not None for x in current) else None,
                        "page_end": max(x[2] for x in current if x[2] is not None) if any(x[2] is not None for x in current) else None,
                        "vector_ids": [x[3] for x in current],
                        "text": "\n\n".join(x[4] for x in current),
                    })
                current, size = [], 0
            if item is not None:
                current.append(item)
                size += len(item[4])
    return passages


def spread(items: list, n: int) -> list:
    """n items evenly spaced from the first to the last (all of them when there are n or fewer)."""
    if n <= 0:
        return []
    if len(items) <= n:
        return list(items)
    if n == 1:
        return [items[len(items) // 2]]
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)]


def passage_key(p: dict) -> str:
    return hashlib.sha1("|".join(sorted(p["vector_ids"])).encode()).hexdigest()


def plan_passages(passages: list, progress: dict, per_unit: int) -> list:
    """The passages to run, unit by unit: enough not-yet-done ones, spread across the unit, to bring
    each unit up to per_unit done passages."""
    by_unit: dict = defaultdict(list)
    for p in passages:
        by_unit[p["unit"]].append(p)
    out = []
    for unit_passages in by_unit.values():
        done = sum(passage_key(p) in progress for p in unit_passages)
        todo = [p for p in unit_passages if passage_key(p) not in progress]
        out.extend(spread(todo, per_unit - done))
    return out


def load_passages(db, vs, book, problems: bool = False) -> list:
    """Every usable passage of one textbook: its chunk rows from Postgres joined to their text in the vector store.
    scripts/agent_questions.py reads passages through this too; problems: the layout for problem questions."""
    from db.models import Chunk

    chunks = db.query(Chunk).filter(Chunk.textbook_id == book.id).all()
    by_vid = {c.vector_id: c for c in chunks}
    docs = vs.get_by_ids(list(by_vid))
    rows = [(by_vid[d.id].unit_or_chapter, by_vid[d.id].section, by_vid[d.id].page_start,
             by_vid[d.id].page_end, d.id, d.page_content) for d in docs if d.page_content]
    return build_passages(rows, problems)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grade", type=int, default=None)
    ap.add_argument("--subject", default=None)
    ap.add_argument("--unit", default=None)
    ap.add_argument("--per-unit", type=int, default=4)
    ap.add_argument("--per-passage", type=int, default=3)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--status", choices=["active", "needs_review"], default="active")
    ap.add_argument("--dry-run", default=None, metavar="FILE")
    ap.add_argument("--pause", type=float, default=15.0)
    args = ap.parse_args()

    from sqlalchemy.exc import IntegrityError

    from config import constants
    from db.models import Textbook
    from db.models_practice import QuizQuestion
    from db.session import SessionLocal
    from llm.client import LLMClient
    from llm.gemini_client import GeminiLLMClient
    from practice.generator import generate_for_passage
    from practice.validate import dup_key
    from retriever.builder import RetrieverBuilder
    from retriever import vectorstore

    db = SessionLocal()
    books = db.query(Textbook)
    if args.grade is not None:
        books = books.filter(Textbook.grade == args.grade)
    if args.subject:
        books = books.filter(Textbook.subject == args.subject.strip().lower())
    books = books.order_by(Textbook.subject, Textbook.grade).all()
    if not books:
        sys.exit("No textbook matches --grade/--subject.")

    vs = vectorstore.get_vector_store(
        collection_name=constants.TEXTBOOK_COLLECTION_NAME,
        embedding_function=RetrieverBuilder().embeddings,
    )
    gen_llm = LLMClient(temperature=0.4, max_tokens=4000)
    # A genuinely different model than gen_llm for the blind second opinion
    # (practice/generator.py's blind_solve) - the same reasoning this project
    # now applies everywhere an AI checks another AI's answer with no human
    # backstop (see exams/store.py's solve_question_crosschecked).
    solve_llm = GeminiLLMClient(temperature=0, max_tokens=2000)

    dry = args.dry_run is not None
    progress = json.load(open(PROGRESS_FILE)) if os.path.exists(PROGRESS_FILE) else {}
    rejected_total, made, ran = Counter(), 0, 0
    kept_by_book = []

    def save_progress():
        if not dry:
            json.dump(progress, open(PROGRESS_FILE, "w"))

    for book in books:
        if args.limit is not None and ran >= args.limit:
            break
        passages = load_passages(db, vs, book)
        if args.unit:
            passages = [p for p in passages if args.unit.lower() in (p["unit"] or "").lower()]
        todo = plan_passages(passages, progress, args.per_unit)
        units = len({p["unit"] for p in passages})
        print(f"\n{book.title} (grade {book.grade} {book.subject}): {units} units, "
              f"{len(passages)} usable passages, {len(todo)} to run")

        existing = [dup_key(q.question, q.options, q.answer_index)
                    for q in db.query(QuizQuestion).filter(QuizQuestion.textbook_id == book.id)]
        book_made = 0
        for p in todo:
            if args.limit is not None and ran >= args.limit:
                break
            ran += 1
            try:
                rejected_log = []
                accepted, rejected = generate_for_passage(gen_llm, solve_llm, p["text"], args.per_passage, existing, rejected_log)
                with open(REJECTED_FILE, "a", encoding="utf-8") as fh:
                    for r in rejected_log:
                        fh.write(json.dumps({**r, "unit": p["unit"], "page": p["page_start"]}, ensure_ascii=False) + "\n")
            except Exception as e:  # model unreachable etc.: stop cleanly, progress is saved
                print(f"  stopped: {e}")
                save_progress()
                db.close()
                return
            rejected_total.update(rejected)
            saved = 0
            for q in accepted:
                where = {"grade": book.grade, "subject": book.subject, "unit_or_chapter": p["unit"],
                         "section": p["section"], "page_start": p["page_start"], "page_end": p["page_end"]}
                if dry:
                    with open(args.dry_run, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({**where, **q}, ensure_ascii=False) + "\n")
                    existing.append(dup_key(q["question"], q["options"], q["answer_index"]))
                    saved += 1
                    continue
                db.add(QuizQuestion(
                    textbook_id=book.id, **where,
                    question=q["question"], options=q["options"], answer_index=q["answer_index"],
                    explanation=q["explanation"], supporting_quote=q["supporting_quote"],
                    kind=q["kind"], verification_code=q["verification_code"],
                    difficulty=q["difficulty"], status=args.status,
                    source_vector_ids=p["vector_ids"], content_hash=q["content_hash"],
                ))
                try:
                    db.commit()
                    existing.append(dup_key(q["question"], q["options"], q["answer_index"]))
                    saved += 1
                except IntegrityError:
                    db.rollback()  # same question already in the bank
            made += saved
            book_made += saved
            progress[passage_key(p)] = {"unit": p["unit"], "page": p["page_start"], "kept": saved}
            save_progress()
            print(f"  {ran:>4}. {str(p['unit'])[:38]:<38} p{p['page_start']}: kept {saved}/{args.per_passage}")
            time.sleep(args.pause)
        kept_by_book.append((book.subject, book.grade, book_made))

    where_to = f"written to {args.dry_run} (nothing saved)" if dry else f"saved (status={args.status})"
    print(f"\n{made} new questions {where_to}, from {ran} passages.")
    for subject, grade, n in kept_by_book:
        print(f"  {subject} grade {grade}: {n}")
    if rejected_total:
        print("Rejected, by reason:")
        for reason, n in rejected_total.most_common():
            print(f"  {n:>4}  {reason}")
        print(f"The rejected questions are listed in {REJECTED_FILE}")
    db.close()


if __name__ == "__main__":
    main()

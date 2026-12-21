"""Copy exam papers that the target database lacks from the local database, with their passages, questions, topic
links and the page photos their figure questions show. Insert-only: a paper the target already has (same identity,
exams/identity.py) is skipped whole, and nothing in the target is updated or deleted.

Record files such as evaluation/solved_answers_*.jsonl name questions by local database id, so they cannot be applied to
another database; this copies the finished rows instead. Ids are assigned by the target.

Without --apply the target is only read, in a read-only transaction, and no photo is sent.

Each paper is one transaction, and its photos are uploaded first, so a paper students can see always has its figures. A
run that stops part-way is continued by running it again. Afterwards the question search index is still to be built for
the new papers (exams/cli.py index).

The env file holds the target's DATABASE_URL, SUPABASE_URL and SUPABASE_SERVICE_KEY; their values are never printed.

Run from backend/ (venv active):
    python scripts/copy_papers_to_database.py --target-env .env.production
    python scripts/copy_papers_to_database.py --target-env .env.production --only biology_2015_model_aaeb --apply
    python scripts/copy_papers_to_database.py --target-env .env.production --apply
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

import storage  # noqa: E402
from db.models import Chunk  # noqa: E402
from exams.identity import QUALIFIERS, paper_dirname  # noqa: E402
from exams.models import EsslcePaper, EsslcePassage, EsslceQuestion, EsslceTopicLink  # noqa: E402

BUCKET = "exam-pages"
IDENTITY = ("subject", "year_ec", *QUALIFIERS)
# columns the target sets itself, or that describe events in the source database only
NOT_COPIED = {"id", "paper_id", "passage_id", "question_id", "created_at", "channel_posted_at"}


def identity(paper) -> dict:
    return {col: getattr(paper, col) for col in IDENTITY}


def _values(row) -> dict:
    """The row's columns to copy. Empty columns are left out: an explicit None in a JSON column is stored as the JSON
    value null, which IS NULL filters do not match."""
    return {c.key: getattr(row, c.key) for c in row.__table__.columns
            if c.key not in NOT_COPIED and getattr(row, c.key) is not None}


def _figure_pages(paper) -> list[int]:
    return sorted({q.figure_page or q.printed_page for q in paper.questions
                   if q.has_diagram and (q.figure_page or q.printed_page)})


def _upload_photos(files: list[tuple[Path, str]]) -> None:
    for local, key in files:
        data, stored = local.read_bytes(), storage.download(BUCKET, key)
        if stored is None:
            storage.upload(BUCKET, key, data)
        elif stored != data:
            raise SystemExit(f"stopped: {key} already exists in storage with different content; not overwritten")


def copy_papers(source, target, apply: bool = False, only: list[str] | None = None, log=print) -> dict:
    """source, target: open sessions on the two databases."""
    present = {tuple(row) for row in target.query(*(getattr(EsslcePaper, c) for c in IDENTITY))}
    papers = (source.query(EsslcePaper)
              .options(selectinload(EsslcePaper.passages),
                       selectinload(EsslcePaper.questions).selectinload(EsslceQuestion.links))
              .order_by(EsslcePaper.id).all())
    names = {paper_dirname(identity(p)) for p in papers}
    if unknown := set(only or ()) - names:
        raise SystemExit(f"no such local paper: {', '.join(sorted(unknown))}")
    total = {"papers": 0, "already_there": 0, "skipped_missing_photo": 0, "questions": 0, "approved": 0,
             "passages": 0, "links": 0, "links_without_target_passage": 0, "photos": 0}

    for paper in papers:
        name = paper_dirname(identity(paper))
        if only and name not in only:
            continue
        if tuple(identity(paper).values()) in present:
            total["already_there"] += 1
            continue
        # local rows can hold an absolute folder; the target and its storage use exams_out/<folder>
        folder = f"exams_out/{Path(paper.source_dir).name}" if paper.source_dir else None
        pages = _figure_pages(paper) if folder else []
        photos = [(Path(paper.source_dir) / f"p{n:02d}.jpg", f"{folder}/p{n:02d}.jpg") for n in pages]
        if missing := [str(local) for local, _ in photos if not local.is_file()]:
            log(f"SKIPPED {name}: photo not found: {', '.join(missing)}")
            total["skipped_missing_photo"] += 1
            continue

        links = [(q, link) for q in paper.questions for link in q.links]
        wanted = sorted({link.vector_id for _, link in links if link.vector_id})
        known = {v for i in range(0, len(wanted), 1000)
                 for (v,) in target.query(Chunk.vector_id).filter(Chunk.vector_id.in_(wanted[i:i + 1000]))}
        approved = sum(q.review_status == "approved" for q in paper.questions)
        log(f"{'copying' if apply else 'would copy'} {name}: {len(paper.questions)} questions ({approved} approved), "
            f"{len(paper.passages)} passages, {len(links)} links, {len(photos)} photos")

        if apply:
            _upload_photos(photos)
            new_paper = EsslcePaper(**{**_values(paper), "source_dir": folder})
            passages = {s.id: EsslcePassage(**_values(s)) for s in paper.passages}
            new_paper.passages = list(passages.values())
            target.add(new_paper)
            for q in paper.questions:
                new_q = EsslceQuestion(**_values(q), passage=passages[q.passage_id] if q.passage_id else None)
                for link in q.links:
                    values = _values(link)
                    if link.vector_id not in known:  # the target's textbooks have no such passage: keep grade and unit
                        values.pop("vector_id", None)
                        values.pop("textbook_id", None)
                    new_q.links.append(EsslceTopicLink(**values))
                new_paper.questions.append(new_q)
            target.commit()
            target.expunge_all()
        total["papers"] += 1
        total["questions"] += len(paper.questions)
        total["approved"] += approved
        total["passages"] += len(paper.passages)
        total["links"] += len(links)
        total["links_without_target_passage"] += sum(link.vector_id not in known for _, link in links)
        total["photos"] += len(photos)
    return total


def main() -> None:
    from dotenv import dotenv_values
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from config.settings import settings
    from db.session import SessionLocal, engine as source_engine

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target-env", required=True, help="env file of the target, e.g. .env.production")
    ap.add_argument("--only", action="append", help="copy this paper only (folder name); may be repeated")
    ap.add_argument("--apply", action="store_true", help="write to the target; without it nothing is written")
    args = ap.parse_args()

    if not Path(args.target_env).is_file():
        raise SystemExit(f"{args.target_env} not found")
    env = dotenv_values(args.target_env)
    if not env.get("DATABASE_URL"):
        raise SystemExit(f"DATABASE_URL is not set in {args.target_env}")
    options = {} if args.apply else {"execution_options": {"postgresql_readonly": True}}
    target_engine = create_engine(env["DATABASE_URL"], pool_pre_ping=True, **options)
    if source_engine.url.host not in ("localhost", "127.0.0.1"):
        raise SystemExit("the source (DATABASE_URL in .env) must be the local database")
    place = lambda url: (url.host, url.port, url.database)  # noqa: E731
    if place(source_engine.url) == place(target_engine.url):
        raise SystemExit("the target is the local database itself")
    has_storage = bool(env.get("SUPABASE_URL") and env.get("SUPABASE_SERVICE_KEY"))
    if not has_storage:
        message = f"SUPABASE_URL / SUPABASE_SERVICE_KEY are not set in {args.target_env}; photos cannot be uploaded"
        if args.apply:
            raise SystemExit(message)
        print(f"NOTE: {message}, so --apply would stop here")
    settings.SUPABASE_URL = env.get("SUPABASE_URL") or ""
    settings.SUPABASE_SERVICE_KEY = env.get("SUPABASE_SERVICE_KEY") or ""

    with SessionLocal() as source, sessionmaker(bind=target_engine, autoflush=False)() as target:
        version = text("select version_num from alembic_version")
        if source.scalar(version) != target.scalar(version):
            raise SystemExit("the two databases are at different migrations; migrate first")
        result = copy_papers(source, target, args.apply, args.only)
    print("\nwritten:" if args.apply else "\nnothing written (add --apply to copy):")
    for key, value in result.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()

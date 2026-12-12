"""Builds the evaluation datasets from the exam bank. Datasets hold question ids only (plus hand-written
items for the unanswerable suite), so they can be committed without copying exam content.

keyed_mcq: approved questions from 2005-2010 papers whose answer is the key that shipped with the paper
(answer_source='official_key'), excluding diagram questions (their figure is not in the text). Sampled
per subject with a fixed seed, so rebuilding gives the same set.

    python -m evaluation.datasets keyed_mcq --per-subject 50
"""
import argparse
import json
import random
from pathlib import Path

from db.session import SessionLocal
from exams.models import EsslcePaper, EsslceQuestion

DATASETS = Path(__file__).parent / "datasets"
SEED = 20261209


def build_keyed_mcq(db, per_subject: int) -> dict:
    rows = (
        db.query(EsslceQuestion.id, EsslcePaper.subject)
        .join(EsslcePaper, EsslcePaper.id == EsslceQuestion.paper_id)
        .filter(
            EsslceQuestion.review_status == "approved",
            EsslceQuestion.answer_source == "official_key",
            EsslceQuestion.has_diagram.is_(False),
            EsslcePaper.year_ec.between(2005, 2010),
        )
        .order_by(EsslceQuestion.id)
        .all()
    )
    by_subject: dict[str, list[int]] = {}
    for qid, subject in rows:
        by_subject.setdefault(subject, []).append(qid)
    rng = random.Random(SEED)
    picked = {s: sorted(rng.sample(ids, min(per_subject, len(ids)))) for s, ids in sorted(by_subject.items())}
    return {"name": "keyed_mcq", "seed": SEED, "per_subject": per_subject, "question_ids": picked}


def load(name: str) -> dict:
    return json.loads((DATASETS / f"{name}.json").read_text(encoding="utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", choices=["keyed_mcq"])
    ap.add_argument("--per-subject", type=int, default=50)
    args = ap.parse_args(argv)
    db = SessionLocal()
    try:
        data = build_keyed_mcq(db, args.per_subject)
    finally:
        db.close()
    out = DATASETS / f"{args.name}.json"
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}: " + ", ".join(f"{s} {len(v)}" for s, v in data["question_ids"].items()))


if __name__ == "__main__":
    main()

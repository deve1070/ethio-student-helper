"""Mark exam questions that need a printed figure, and the page it is on, from a checked record such as
evaluation/figure_pages_2026-12-12.json.

Each entry names a paper (subject, year_ec, exam_kind and any other identity field that differs from the default),
an item number, and figure_page: the printed page holding the map or table, or null for the question's own page.
The question gets has_diagram = true and that figure_page, so students are shown the real page photo. Nothing else
changes. Running it twice changes nothing; a paper or item that is not found is reported, not guessed.

    python scripts/apply_figure_pages.py evaluation/figure_pages_2026-12-12.json [--dry-run]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.session import SessionLocal  # noqa: E402
from exams.identity import QUALIFIERS  # noqa: E402
from exams.models import EsslcePaper, EsslceQuestion  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("record")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    entries = json.load(open(args.record, encoding="utf-8"))["questions"]
    db = SessionLocal()
    changed, missing = [], []
    try:
        for e in entries:
            key = {q: "" for q in QUALIFIERS} | {"exam_kind": "national"} | e["paper"]
            paper = db.query(EsslcePaper).filter_by(**key).one_or_none()
            q = paper and db.query(EsslceQuestion).filter_by(paper_id=paper.id, item_no=e["item_no"]).one_or_none()
            if q is None:
                missing.append(f"{e['paper']} item {e['item_no']}")
                continue
            if q.has_diagram and q.figure_page == e["figure_page"]:
                continue
            q.has_diagram, q.figure_page = True, e["figure_page"]
            changed.append(f"{paper.title} item {q.item_no}: figure on page {e['figure_page'] or q.printed_page}")
        db.rollback() if args.dry_run else db.commit()
    finally:
        db.close()
    print(f"{'would change' if args.dry_run else 'changed'} {len(changed)}" + "".join(f"\n  {c}" for c in changed))
    if missing:
        print(f"NOT FOUND {len(missing)}" + "".join(f"\n  {m}" for m in missing))
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())

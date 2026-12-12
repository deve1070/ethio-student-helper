"""Give every stored exam question the heading it really falls under (exams/tools.scope_sections).

A heading that prints its item range ("Questions 51-55 are based on the table below") was carried forward by the
transcription onto the items after its range, so those items showed students the wrong directions (and sometimes the
wrong table). Each paper's questions are walked in item order: an item outside the range of the heading it carries
gets the broader heading that heading sat inside, or none.

Only the heading changes; question text, options, answers and approvals are untouched. The result depends only on
the stored headings, so running it on any copy of the database (local, then production) gives the same change, and
running it twice changes nothing.

    python scripts/fix_heading_scope.py [--kind national|pilot|model] [--dry-run]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.session import SessionLocal  # noqa: E402
from exams.identity import EXAM_KINDS  # noqa: E402
from exams.models import EsslcePaper  # noqa: E402
from exams.tools import scope_sections  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=EXAM_KINDS)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    db = SessionLocal()
    total = 0
    try:
        query = db.query(EsslcePaper)
        if args.kind:
            query = query.filter(EsslcePaper.exam_kind == args.kind)
        for paper in query.order_by(EsslcePaper.subject, EsslcePaper.year_ec).all():
            qs = sorted(paper.questions, key=lambda q: q.item_no)
            changed = []
            for q, section in zip(qs, scope_sections([(q.item_no, q.section) for q in qs])):
                if section != q.section:
                    changed.append(f"{q.item_no}: {(q.section or '-')[:50]!r} -> {(section or '-')[:50]!r}")
                    q.section = section
            if changed:
                total += len(changed)
                print(f"{paper.title}: {len(changed)} question(s)")
                for c in changed:
                    print(f"  {c}")
        if args.dry_run:
            db.rollback()
        else:
            db.commit()
    finally:
        db.close()
    print(f"{'would change' if args.dry_run else 'changed'} {total} heading(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

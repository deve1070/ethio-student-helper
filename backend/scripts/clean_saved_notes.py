"""Repair the formula formatting of study notes that were saved before utils/latex_text.py cleaned them. Only delimiters
and LaTeX commands change, never the wording; notes that need nothing are left alone.

Run from backend/ (venv active), against the database in DATABASE_URL:
    python scripts/clean_saved_notes.py            # show what would change; write nothing
    python scripts/clean_saved_notes.py --apply
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from notes.models import StudyNote  # noqa: E402
from utils.latex_text import clean_latex_text as clean  # noqa: E402


def clean_notes(db, log=print) -> int:
    changed = 0
    for note in db.query(StudyNote).order_by(StudyNote.id):
        sections = [{**s, "heading": clean(s["heading"]), "summary": clean(s["summary"]),
                     "examples": [clean(e) for e in s.get("examples") or []]} for s in note.sections]
        overview = clean(note.overview)
        before = [note.overview] + [t for s in note.sections for t in (s["heading"], s["summary"], *(s.get("examples") or []))]
        after = [overview] + [t for s in sections for t in (s["heading"], s["summary"], *s["examples"])]
        fixed = [(b, a) for b, a in zip(before, after) if b != a]
        if not fixed:
            continue
        changed += 1
        log(f"note {note.id} ({note.subject} grade {note.grade}, {note.unit}): {len(fixed)} texts")
        for b, a in fixed:
            log(f"  - {b!r}\n  + {a!r}")
        note.overview, note.sections = overview, sections
    return changed


if __name__ == "__main__":
    from db.session import SessionLocal

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="write the repaired notes; without it nothing is written")
    args = ap.parse_args()
    with SessionLocal() as session:
        n = clean_notes(session)
        session.commit() if args.apply else session.rollback()
    print(f"\n{n} notes {'repaired' if args.apply else 'would be repaired (nothing written)'}")

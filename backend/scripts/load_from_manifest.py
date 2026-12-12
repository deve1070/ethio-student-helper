"""Load every extracted paper listed in exams/content/intake_manifest.json into the exam tables, with its mock-exam
time and its publisher's answer key (stored as publisher_key, never as an official key).

A paper is loaded only when its extract folder is complete: no failed page and no paper-level FAIL (missing or
duplicate item numbers). Those are listed instead, for a re-read or a look at the photo. Question-level flags do not
block loading: flagged questions stay out of the student pool until they are solved and approved.

Already-loaded papers are skipped (loading is never destructive here; use `python -m exams.cli load --replace` by
hand for a paper that must be reloaded).

    python scripts/load_from_manifest.py [--only model|pilot|national] [--dry-run]
"""
import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from db.session import SessionLocal  # noqa: E402
from exams import store  # noqa: E402
from exams.identity import paper_dirname, paper_key  # noqa: E402
from exams.models import EsslcePaper  # noqa: E402

CONTENT = BACKEND / "exams" / "content"
KEYS = BACKEND / "evaluation" / "publisher_keys"


def blockers(folder: Path) -> list[str]:
    if not (folder / "paper.json").exists():
        return ["not extracted yet"]
    meta = json.loads((folder / "paper.json").read_text(encoding="utf-8"))
    out = [f"pages {meta['failed_pages']} have no transcription"] if meta.get("failed_pages") else []
    out += [m for lvl, m in meta.get("issues", []) if lvl == "FAIL" and not m.startswith("Q") and "no transcription" not in m]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=("national", "pilot", "model"))
    ap.add_argument("--out", default="exams_out")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    entries = [e for e in json.loads((CONTENT / "intake_manifest.json").read_text(encoding="utf-8"))
               if e["status"] == "load" and (not args.only or e["exam_kind"] == args.only)]
    db = SessionLocal()
    loaded, skipped, held = [], [], []
    try:
        for e in entries:
            folder = BACKEND / args.out / paper_dirname(e)
            if db.query(EsslcePaper).filter_by(**paper_key(e)).first():
                skipped.append(folder.name)
                continue
            why = blockers(folder)
            if why:
                held.append(f"{folder.name}: {'; '.join(why)}")
                continue
            if args.dry_run:
                loaded.append(folder.name)
                continue
            paper = store.load_paper(db, folder, log=lambda *_: None)
            if e.get("duration_minutes"):
                store.set_duration(db, paper, e["duration_minutes"])
            note = ""
            if e.get("key_path"):
                key = store.read_key_file(KEYS / (Path(e["key_path"]).stem + ".txt"))
                res = store.attach_key(db, paper, key, log=lambda *_: None)
                note = f", publisher key on {res['attached']} questions" + (f" ({len(res['problems'])} problems)" if res["problems"] else "")
            loaded.append(f"{paper.title} [{len(paper.questions)} questions{note}]")
    finally:
        db.close()
    print(f"LOADED {len(loaded)}" + ("" if not loaded else "\n  " + "\n  ".join(loaded)))
    print(f"ALREADY LOADED {len(skipped)}")
    print(f"HELD BACK {len(held)}" + ("" if not held else "\n  " + "\n  ".join(held)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

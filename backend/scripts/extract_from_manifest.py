"""Extract, check and re-read every paper listed in exams/content/intake_manifest.json, several papers at a time.

The manifest (written at intake) names each file's paper identity: kind, publisher, subject, year, stream, round, pilot
booklet code and expected item range. For each entry with status "load" this runs, in order:
  1. python -m exams.cli extract ...   (skipped when the extract folder already has paper.json with no failed page)
     or, for a folder already extracted, python -m exams.cli reparse <folder> (current parser and checks, no vision)
  2. python -m exams.cli reread <folder>   (re-reads the items the checks flag, from the page photos)
Loading stays a separate, reviewed step (python -m exams.cli load <folder>).

    python scripts/extract_from_manifest.py --vision-model gemini-3.5-flash-lite --workers 2 [--only model|pilot|national]

The Gemini free tier allows 15 requests a minute for flash-lite: two workers with a 4-second pause stay under it.
"""
import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from exams.identity import paper_dirname  # noqa: E402

CONTENT = BACKEND / "exams" / "content"


def commands(e: dict, model: str, out: Path, pause: float) -> tuple[Path, list[list[str]]]:
    folder = out / paper_dirname(e)
    py = [sys.executable, "-m", "exams.cli"]
    extract = py + ["extract", str(CONTENT / e["path"]), "--subject", e["subject"], "--year-ec", str(e["year_ec"]),
                    "--kind", e["exam_kind"], "--expected", e["expected"], "--vision-provider", "gemini",
                    "--vision-model", model, "--pause", str(pause), "--out", str(out)]
    for flag, key in (("--provider", "provider"), ("--form", "form"), ("--stream", "stream"), ("--round", "round"),
                      ("--booklet-code", "booklet_code"), ("--year-gc", "year_gc")):
        if e.get(key):
            extract += [flag, str(e[key])]
    reread = py + ["reread", str(folder), "--vision-model", model, "--pause", str(pause)]
    reparse = py + ["reparse", str(folder)]
    done = (folder / "paper.json").exists() and not json.loads((folder / "paper.json").read_text())["failed_pages"]
    review = folder / "review.txt"
    if done and review.exists() and "REREAD" in review.read_text(encoding="utf-8"):
        # complete and already re-read: extract and reparse both rebuild questions.jsonl from the page transcripts
        # (dropping the re-read records), so the paper is left as it is
        return folder, []
    # a folder extracted earlier is rebuilt with the current parser and checks first (no vision calls), then re-read
    return folder, ([reparse] if done else [extract]) + [reread]


def run(e: dict, model: str, out: Path, pause: float) -> str:
    folder, cmds = commands(e, model, out, pause)
    log = out / "_logs" / f"{folder.name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        for cmd in cmds:
            f.write(f"\n$ {' '.join(cmd)}\n")
            f.flush()
            if subprocess.run(cmd, cwd=BACKEND, stdout=f, stderr=subprocess.STDOUT).returncode:
                return f"FAILED {folder.name} (see {log})"
    return f"done {folder.name}" if cmds else f"kept {folder.name}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vision-model", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--pause", type=float, default=4.0, help="seconds between vision calls within one paper")
    ap.add_argument("--only", choices=("national", "pilot", "model"))
    ap.add_argument("--out", default="exams_out")
    args = ap.parse_args()
    entries = [e for e in json.loads((CONTENT / "intake_manifest.json").read_text(encoding="utf-8"))
               if e["status"] == "load" and (not args.only or e["exam_kind"] == args.only)]
    out = BACKEND / args.out
    with ThreadPoolExecutor(args.workers) as pool:
        for msg in pool.map(lambda e: run(e, args.vision_model, out, args.pause), entries):
            print(msg, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

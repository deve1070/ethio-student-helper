"""Re-read the items the extraction checks flagged, from the page photos, before a paper is loaded.

`extract` writes an extract folder (pNN.jpg photos, questions.jsonl, passages.json). `reread` runs the checks of
exams/audit.py on that folder; every flagged item is sent back to the vision model with its page photo (and the
neighbouring page, since a question, its options or its passage often continue across a page break), the stored
transcription, and the named fault. The model returns the corrected item, which replaces the record. A passage
whose opening paragraphs or a middle paragraph are missing is re-transcribed the same way.

Nothing is lost: every replaced record is kept in reread_log.jsonl with the fault that triggered it, and the
remaining findings are written to review.txt. Running it twice re-reads only what is still flagged.

    python -m exams.cli reread exams_out/biology_2015_model_aaeb --vision-model gemini-3.5-flash-lite
"""
import io
import json
import time
from pathlib import Path

from . import audit
from .audit import ITEM_CODES, PHOTO_CHECKED, VALIDATE_FAULTS, text_faults
from .tools import stem_lines

PASSAGE_CODES = {"passage_starts_late", "passage_paragraph_gap", "repeated_text"}

ITEM_PROMPT = """You are correcting ONE question that was transcribed from an exam booklet photo. The photo shows its \
printed page, and the neighbouring page when the question, its options or its passage continue across the break.

Copy the words exactly as printed (including spelling mistakes; never correct, translate, summarise or answer). \
Ignore pen marks, ticks and circles. Write each blank as ______. Use plain notation for maths and chemistry \
(x^2, H2SO4) or LaTeX inside \\( \\). If a word is unreadable write [?].

Return ONLY a JSON object:
{"item_no": <number>, "stem": "<the full stem; for a dialogue item EVERY speaker line, one per line, with the blank>",
 "options": ["<A>", "<B>", "<C>", "<D>"],
 "section": "<the heading and directions printed above this item's group, or null if none applies to it>",
 "passage_title": "<the title of the reading passage this item asks about, or null>",
 "table": "<a table or data the stem needs, written as rows 'a | b | c', or null>",
 "has_diagram": <true only if answering needs a figure, graph or map that cannot be written as text>,
 "diagram_note": "<one sentence describing that figure, or null>"}"""

PASSAGE_PROMPT = """You are re-transcribing ONE reading passage from exam booklet photos (it may run across pages). \
Copy every paragraph exactly as printed, in order, with its printed paragraph number when there is one. Do not \
include questions. Never correct, translate or summarise. Unreadable words: [?].

Return ONLY a JSON object: {"title": "<printed title or null>", "paragraphs": [{"n": 1, "text": "..."}, ...]}"""


def _load(folder: Path) -> tuple[list, dict]:
    recs = [json.loads(l) for l in (folder / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    passages = json.loads((folder / "passages.json").read_text(encoding="utf-8"))
    return recs, passages


def _audit_shape(recs: list, passages: dict) -> tuple[list, dict]:
    items = [{"n": r["item_no"], "stem": r["stem"], "options": r["options"], "section": r.get("section"),
              "passage": r.get("passage_key"), "diagram": bool(r.get("has_diagram"))} for r in recs]
    shaped = {}
    for key, p in passages.items():
        paras = p.get("paragraphs") or []
        shaped[key] = {"title": p.get("title"), "text": "\n\n".join(f"({x['n']}) {x['text']}" for x in paras),
                       "first_paragraph": paras[0]["n"] if paras else None}
    return items, shaped


def findings(folder: Path) -> list:
    recs, passages = _load(folder)
    return audit.audit_items(*_audit_shape(recs, passages))


def page_photo(folder: Path, pages: list[int]) -> bytes | None:
    """The given printed pages side by side as one JPEG (pages that have no photo are skipped)."""
    from PIL import Image

    imgs = [Image.open(folder / f"p{pg:02d}.jpg").convert("RGB") for pg in pages if (folder / f"p{pg:02d}.jpg").exists()]
    if not imgs:
        return None
    h = max(i.height for i in imgs)
    sheet = Image.new("RGB", (sum(i.width for i in imgs), h), "white")
    x = 0
    for i in imgs:
        sheet.paste(i, (x, 0))
        x += i.width
    if sheet.width > 2400:  # keep the request size reasonable; pages stay legible at this width
        sheet = sheet.resize((2400, round(sheet.height * 2400 / sheet.width)))
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def _passage_key(passages: dict, title: str | None, current: str | None) -> str | None:
    if not title:
        return current
    norm = " ".join(title.lower().split())
    for key, p in passages.items():
        if " ".join((p.get("title") or "").lower().split()) == norm:
            return key
    return current


def run_reread(folder: Path, item_call, passage_call, parse_json, log=print, pause_seconds: float = 5.0) -> dict:
    """item_call / passage_call: call(jpeg_bytes, note) -> text (llm.vision.make_gemini_vision_call with ITEM_PROMPT
    and PASSAGE_PROMPT). parse_json: text -> dict | None."""
    recs, passages = _load(folder)
    by_item = {r["item_no"]: r for r in recs}
    log_path = folder / "reread_log.jsonl"
    # repaired from the text alone, before anything is re-read: options that repeat their own printed letters, and
    # " | " line breaks between a dialogue's turns or an ordering item's lettered sentences (tools.stem_lines)
    letters = []
    for r in recs:
        fixed = {}
        if any(code == "option_letter_in_text" for _n, _l, code, _m in audit.check_options(_audit_shape([r], {})[0][0])):
            fixed["options"] = [audit.strip_own_letter(L, o) for L, o in zip("ABCD", r["options"])]
        if stem_lines(r["stem"]) != r["stem"]:
            fixed["stem"] = stem_lines(r["stem"])
        if fixed:
            with log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"item_no": r["item_no"], "faults": sorted(fixed), "before": dict(r)},
                                   ensure_ascii=False) + "\n")
            r.update(fixed)
            letters.append(f"item {r['item_no']}")
    found = audit.audit_items(*_audit_shape(recs, passages))
    item_faults, passage_faults = {}, {}
    checked = {r["item_no"]: {f.split(":", 1)[1].strip() for f in r.get("flags") or [] if f.startswith(PHOTO_CHECKED + ":")}
               for r in recs}
    for n, _lvl, code, msg in found:
        if n is not None and code in ITEM_CODES and code in checked.get(n, ()):
            continue  # a person already compared this fault with the photo: printed that way
        if n is not None and code in ITEM_CODES:
            item_faults.setdefault(n, []).append(f"{code}: {msg}")
        elif n is None and code in PASSAGE_CODES:
            key = msg.split()[1].rstrip(":")
            passage_faults.setdefault(key, []).append(f"{code}: {msg}")
    # faults found by tools.validate when the paper was parsed (kept on each record's flags): missing or empty options,
    # or options that arrived for an item whose own Q line was dropped
    for r in recs:
        for f in r.get("flags") or []:
            if f.startswith(VALIDATE_FAULTS):
                item_faults.setdefault(r["item_no"], []).append(f)
    changed, failed = letters, []
    calls = 0
    for key, faults in passage_faults.items():
        p = passages.get(key)
        if not p:
            continue
        pages = sorted(set(p.get("pages") or []))
        jpg = page_photo(folder, pages[:3]) if pages else None
        if jpg is None:
            failed.append(f"passage {key}: no page photo")
            continue
        if calls and pause_seconds:
            time.sleep(pause_seconds)
        calls += 1
        try:
            data = parse_json(passage_call(jpg, f"Passage to re-transcribe: {p.get('title')!r}. Problems: {'; '.join(faults)}"))
        except Exception as e:  # noqa: BLE001 - one failed call (rate limit, provider error) never stops the paper
            failed.append(f"passage {key}: {type(e).__name__}")
            continue
        paras = (data or {}).get("paragraphs")
        if not paras or not all(isinstance(x, dict) and x.get("text") for x in paras):
            failed.append(f"passage {key}: the model returned nothing usable")
            continue
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"passage": key, "faults": faults, "before": p}, ensure_ascii=False) + "\n")
        p["paragraphs"] = [{"n": int(x.get("n") or i + 1), "text": x["text"].strip()} for i, x in enumerate(paras)]
        p["title"] = data.get("title") or p.get("title")
        changed.append(f"passage {key}")
    for n, faults in sorted(item_faults.items()):
        r = by_item[n]
        pg = r.get("printed_page")
        jpg = page_photo(folder, [pg - 1, pg, pg + 1] if pg else [])
        if jpg is None:
            failed.append(f"item {n}: no page photo")
            continue
        if calls and pause_seconds:
            time.sleep(pause_seconds)
        calls += 1
        stored = {k: r.get(k) for k in ("item_no", "stem", "options", "section", "has_diagram", "diagram_note")}
        note = (f"The question to correct is item {n}, printed on page {pg} (the middle page when three are shown).\n"
                f"Stored transcription: {json.dumps(stored, ensure_ascii=False)}\nProblems found: {'; '.join(faults)}")
        try:
            data = parse_json(item_call(jpg, note))
        except Exception as e:  # noqa: BLE001 - as above
            failed.append(f"item {n}: {type(e).__name__}")
            continue
        if not data or int(data.get("item_no") or -1) != n or len(data.get("options") or []) != 4:
            failed.append(f"item {n}: the model returned nothing usable")
            continue
        new = dict(r)
        stem = stem_lines(data["stem"].strip())
        if data.get("table"):
            stem = f"{stem}\n{data['table'].strip()}"
        # a model sometimes returns an option with its printed letter ("A. y = 5x + 1"): the letter is not the text
        options = [audit.strip_own_letter(L, str(o)) for L, o in zip("ABCD", data["options"])]
        new.update(stem=stem, options=options, section=data.get("section") or None,
                   passage_key=_passage_key(passages, data.get("passage_title"), r.get("passage_key")),
                   has_diagram=bool(data.get("has_diagram")), diagram_note=data.get("diagram_note"))
        new["flags"] = [f for f in r.get("flags") or [] if not text_faults([f])]
        if new == r:
            continue
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"item_no": n, "faults": faults, "before": r}, ensure_ascii=False) + "\n")
        by_item[n] = new
        changed.append(f"item {n}")
    recs = [by_item[r["item_no"]] for r in recs]
    remaining = audit.audit_items(*_audit_shape(recs, passages))
    # each record's audit flags become exactly what the audit finds now: a fault the re-read did not clear stays, so
    # loading and solving still see it (audit.text_faults), and a flag the current checks no longer raise goes
    found_now = {}
    for n, _lvl, code, msg in remaining:
        if n in by_item and code in ITEM_CODES:
            found_now.setdefault(n, []).append(f"{code}: {msg}")
    for n, r in by_item.items():
        r["flags"] = [f for f in r.get("flags") or [] if f.split(":")[0] not in ITEM_CODES] + found_now.get(n, [])
    (folder / "questions.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")
    (folder / "passages.json").write_text(json.dumps(passages, ensure_ascii=False, indent=2), encoding="utf-8")
    review = folder / "review.txt"
    lines = ["", "REREAD", f"  changed: {', '.join(changed) or 'nothing'}", f"  not changed: {'; '.join(failed) or '-'}",
             "  still flagged after reread:"] + [f"    {'Q' + str(n) if n else 'paper'}: {lvl} {code}: {msg}"
                                                 for n, lvl, code, msg in remaining]
    with review.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    log("\n".join(lines))
    return {"changed": changed, "failed": failed, "remaining": remaining}

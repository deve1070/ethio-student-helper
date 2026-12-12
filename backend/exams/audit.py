"""Automatic checks for the extraction faults found by hand in December 2026, so a paper comes out of extraction with
each suspect item flagged and its reason named.

The checks read one neutral shape, so they run both on a fresh transcript (tools.validate, before `load`) and on
questions already in the database (audit_paper, to measure what an older paper still holds):

    item:     {"n": item number, "stem": str, "options": [4 str], "section": str | None,
               "passage": passage key | None, "diagram": bool}
    passages: {key: {"title": str | None, "text": str, "first_paragraph": int | None}}

Each finding is (n, level, code, message); n is None for a passage-level finding. level is "FAIL" (the item cannot be
right as stored) or "WARN" (likely wrong, needs a look). Codes:

  dialogue_incomplete     a dialogue item keeps only the blank speaker line, so the conversation it answers is lost
  section_out_of_range    an item carries a heading whose printed range ("Questions 91-94 ...") does not include it
  passage_unlinked        an item inside a passage's printed range has no passage
  passage_mismatch        an item inside passage X's printed range is linked to passage Y
  passage_starts_late     a passage's first paragraph is numbered above 1: its opening paragraphs were not transcribed
  passage_paragraph_gap   a paragraph number is skipped inside a passage
  options_borrowed        two items under different headings have the same four options (one took the other's)
  option_holds_stem       only option A ends with "?", in lower case, while the stem asks nothing: the stem ran into A
  unreadable_text         replacement characters, [?], or a lost sign between two terms ("6i ? 6j"), within one field
  identical_options       two options with the same text (a misread, or a printing error the solvers must see)
  figure_not_transcribed  the stem refers to a table, graph, map or figure that is neither transcribed nor marked
  repeated_text           the same long sentence appears twice in one stem or passage (a vision model repeating itself)
  option_letter_in_text   the options carry their own printed letters ("A. y = 5x + 1")
  table_flattened         a table's rows run together on one line ("| 1 | 0.5 | 10 | 2 | 0.5 | 20 ..."), at least 8 cells
"""
import re

# Faults in a question's own text: the item codes above, plus the faults tools.validate records on a parsed record's
# flags (missing or empty options, options that arrived for an item whose Q line was lost, an empty stem). A question
# carrying one is re-read from its photo (exams/reread.py) and is never approved automatically (exams/store.py).
ITEM_CODES = {
    "dialogue_incomplete", "section_out_of_range", "passage_unlinked", "passage_mismatch", "options_borrowed",
    "option_holds_stem", "unreadable_text", "identical_options", "figure_not_transcribed", "repeated_text",
    "option_letter_in_text", "table_flattened",
}
VALIDATE_FAULTS = ("options present", "an empty option", "option ", "empty stem")


PHOTO_CHECKED = "photo_checked"


def text_faults(flags) -> list[str]:
    """The flags (stored as "code: message" or a validate message) that say the question's text is wrong. A fault a
    person compared with the page photo and found printed that way is recorded as "photo_checked: <code>" and no
    longer counts (two identical wrong options, when the right answer is still a single option)."""
    flags = flags or []
    checked = {f.split(":", 1)[1].strip() for f in flags if f.startswith(PHOTO_CHECKED + ":")}
    return [f for f in flags if (f.split(":")[0] in ITEM_CODES and f.split(":")[0] not in checked)
            or f.startswith(VALIDATE_FAULTS)]


_BLANK = re.compile(r"_{3,}|\.{5,}")
# A speaker turn: a short name or role ("Police officer", "Wheel chair user") at the start of a line, then a colon.
# "Note:" and "Example:" are not speakers.
_SPEAKER = re.compile(r"^\s*([A-Za-z][A-Za-z'.0-9]*(?: [A-Za-z'.0-9]+){0,2})\s*:", re.M)
_NOT_SPEAKERS = {"note", "example", "instruction", "instructions", "directions", "direction", "answer", "hint", "given"}
_DIALOGUE_HEADING = re.compile(r"dialog|conversation|communicative", re.I)
# "Questions 11-14", "Items 19 - 44", "(66-99)", "questions 95-100" - the printed range a heading or passage covers.
_RANGE = re.compile(r"(?:questions?|items?|nos?\.?|q\.?)?\s*\(?\b(\d{1,3})\s*(?:-|–|—|to)\s*(\d{1,3})\b\)?", re.I)
_RANGE_WORD = re.compile(r"\b(?:questions?|items?)\b", re.I)
_UNREADABLE = re.compile(r"\[\?\]|�|(?<=[A-Za-z0-9]) \? (?=\w)")
# "the graph below", "the following table", "the accompanying map" - not "the graph of f(x)" (a function's graph needs
# no picture to answer) and not "the data" alone (data written into the stem is common).
# What may follow a figure word when it does NOT point at a printed figure: "the graph of f", "the graph f", "the curve
# y = x^2" (a function written in the stem), "data given as: 4, 6, 8" (the data is in the stem), or the word used as a
# modifier ("map projection", "map scale", "table salt", "sketch map"). "On the table" / "from the table" is a piece of
# furniture in the story ("the dictionary on the table"), not a printed table.
_NOT_A_FIGURE = (r"(?!\s+(?:of|as)\b|\s*[:=]|\s+(?:\$|\\\()?[a-zA-Z](?:\s*[(=]|\b(?!\s*\.))"
                 r"|\s+(?:projections?|scales?|reading|skills?|types?|salt|tennis|map)\b)")
_FIGURE_REF = re.compile(
    r"(?<!\bon\s)(?<!\bfrom\s)\b(?:the|this|following|given|above|below|accompanying|attached)\s+(?!periodic\b)(?:\w+\s+)?"
    r"(?:table|graph|figure|diagram|(?<!sketch\s)map|chart|circuit|curve|sketch)\b" + _NOT_A_FIGURE +
    r"|\b(?:table|graph|figure|diagram|map|chart|circuit|sketch|data)\s+(?:below|above|shown|given)\b" + _NOT_A_FIGURE,
    re.I,
)
_OWN_LETTER = re.compile(r"^\s*([A-D])\s*[.)]\s*")


def strip_own_letter(letter: str, option: str) -> str:
    """"A. y = 5x + 1" in position A -> "y = 5x + 1"; any other text is returned stripped and otherwise unchanged."""
    m = _OWN_LETTER.match(option)
    return option[m.end():].strip() if m and m.group(1) == letter else option.strip()
_TABLE_TEXT = re.compile(r"\|.*\||\t")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_SENTENCE = re.compile(r"[^.?!]{40,}[.?!]")


def heading_range(text: str | None) -> tuple[int, int] | None:
    """The item range a heading prints ("Questions 91-94 are based on ..." -> (91, 94)), or None.

    A bare "(66-99)" counts only when the heading also says question(s)/item(s) or the pair looks like item numbers
    in a heading (low <= high, span under 60); a year range or a page range is never taken."""
    if not text:
        return None
    for m in _RANGE.finditer(text):
        lo, hi = int(m.group(1)), int(m.group(2))
        if not (1 <= lo < hi <= 200 and hi - lo < 60):
            continue
        if _RANGE_WORD.search(m.group(0)) or _RANGE_WORD.search(text) or m.group(0).lstrip().startswith("("):
            return lo, hi
    return None


# a second turn on the same line: "Student: I missed the bus. Teacher: its strange. ______?"
_SPEAKER_MID = re.compile(r"(?<=[.!?])\s+([A-Z][A-Za-z'.]*(?: [A-Z][A-Za-z'.]*)?)\s*:")


def _speakers(stem: str) -> list[str]:
    found = sorted([(m.start(), m.group(1)) for m in _SPEAKER.finditer(stem)]
                   + [(m.start(), m.group(1)) for m in _SPEAKER_MID.finditer(stem)])
    return [s for _, s in found if s.split()[0].lower() not in _NOT_SPEAKERS]


def check_dialogue(item: dict) -> list:
    stem, section = item["stem"] or "", item.get("section") or ""
    if not _BLANK.search(stem):
        return []
    turns = _speakers(stem)
    under_dialogue_heading = bool(_DIALOGUE_HEADING.search(section))
    if turns and len(turns) < 2 and (under_dialogue_heading or stem.strip().startswith(turns[0])):
        return [(item["n"], "FAIL", "dialogue_incomplete",
                 f"only one speaker turn ({turns[0]}) before the blank; the rest of the conversation is missing")]
    if under_dialogue_heading and not turns:
        return [(item["n"], "WARN", "dialogue_incomplete", "under a dialogue heading but no speaker turn in the stem")]
    return []


def check_section_range(item: dict) -> list:
    rng = heading_range(item.get("section"))
    if rng and not rng[0] <= item["n"] <= rng[1]:
        return [(item["n"], "FAIL", "section_out_of_range",
                 f"its heading covers items {rng[0]}-{rng[1]}: the heading belongs to other items")]
    return []


def check_options(item: dict) -> list:
    out = []
    stem, opts = item["stem"] or "", [o or "" for o in item["options"]]
    # The printed stem ran on into option A: only A ends with "?" and it reads as a continuation (lowercase start).
    if not item.get("diagram") and "?" not in stem and not _BLANK.search(stem) and opts and opts[0][:1].islower() and opts[0].rstrip().endswith("?") \
            and not any(o.rstrip().endswith("?") for o in opts[1:]):
        out.append((item["n"], "WARN", "option_holds_stem",
                    "option A ends with '?' and starts in lower case: the end of the stem was read as option A"))
    # each field on its own: joined, a stem's closing "?" followed by option A's text reads as a lost sign
    for text in (stem, *opts):
        m = _UNREADABLE.search(text)
        if m:
            out.append((item["n"], "WARN", "unreadable_text", f"unreadable or lost character near {text[max(0, m.start() - 15):m.end() + 15]!r}"))
            break
    if sum(1 for L, o in zip("ABCD", opts) if (m := _OWN_LETTER.match(o)) and m.group(1) == L) >= 2:
        out.append((item["n"], "FAIL", "option_letter_in_text", "the options repeat their own letters (\"A. ...\")"))
    if any(line.count(" | ") >= 7 for line in stem.splitlines()):
        out.append((item["n"], "FAIL", "table_flattened", "a table's rows were run together on one line"))
    filled = [" ".join(o.split()) for o in opts if o.strip()]
    if len(set(filled)) != len(filled):
        out.append((item["n"], "FAIL", "identical_options", "two options have the same text: misread, or printed that way"))
    # the stem, or the heading the item sits under ("Questions 95-100 are based on the attached map")
    heading = item.get("section") or ""
    ref = _FIGURE_REF.search(stem) or _FIGURE_REF.search(heading)
    has_data = any(_TABLE_TEXT.search(t) or len(_NUMBER.findall(t)) >= 6 for t in (stem, heading))
    if not item.get("diagram") and ref and not has_data:
        out.append((item["n"], "WARN", "figure_not_transcribed",
                    f"refers to '{ref.group(0)}' but no table or figure is transcribed or marked"))
    out += _repeated(item["n"], stem)
    return out


def _repeated(n, text: str) -> list:
    seen = set()
    for s in _SENTENCE.findall(text or ""):
        key = " ".join(s.lower().split())
        if key in seen:
            return [(n, "WARN", "repeated_text", f"a sentence appears twice: {s.strip()[:80]!r}")]
        seen.add(key)
    return []


def check_borrowed_options(items: list) -> list:
    """Two items with the same four options but different headings: one of them carries the other's options.
    Items under one heading may share options on purpose (a comparison set: "P is greater / Q is greater / ...")."""
    out, by_options = [], {}
    for it in items:
        key = tuple(" ".join((o or "").lower().split()) for o in it["options"])
        if not all(key):
            continue
        by_options.setdefault(key, []).append(it)
    for group in by_options.values():
        if len(group) > 1 and len({(it.get("section") or "") for it in group}) > 1:
            nums = [it["n"] for it in group]
            for it in group:
                out.append((it["n"], "WARN", "options_borrowed", f"same four options as items {nums} under another heading"))
    return out


def check_passages(items: list, passages: dict) -> list:
    out = []
    ranges = {}
    for key, p in passages.items():
        rng = heading_range(p.get("title"))
        if rng is None:  # the passage's own title gives no range: take the heading of the items linked to it
            linked = [it for it in items if it.get("passage") == key]
            rng = next((heading_range(it.get("section")) for it in linked if heading_range(it.get("section"))), None)
        if rng:
            ranges[key] = rng
        first = p.get("first_paragraph")
        if first and first > 1:
            out.append((None, "FAIL", "passage_starts_late",
                        f"passage {key} starts at paragraph ({first}): paragraphs before it were not transcribed"))
        nums = [int(x) for x in re.findall(r"^\((\d+)\)", p.get("text") or "", re.M)]
        gaps = [b for a, b in zip(nums, nums[1:]) if b != a + 1]
        if gaps:
            out.append((None, "WARN", "passage_paragraph_gap", f"passage {key}: paragraph numbering jumps before ({gaps[0]})"))
        out += [(None, lvl, code, f"passage {key}: {msg}") for _, lvl, code, msg in _repeated(None, p.get("text"))]
    for it in items:
        inside = [k for k, (lo, hi) in ranges.items() if lo <= it["n"] <= hi]
        if len(inside) != 1:
            continue
        want = inside[0]
        if it.get("passage") is None:
            out.append((it["n"], "FAIL", "passage_unlinked", f"inside passage {want}'s printed range but linked to no passage"))
        elif it["passage"] != want:
            out.append((it["n"], "FAIL", "passage_mismatch",
                        f"inside passage {want}'s printed range but linked to passage {it['passage']}"))
    return out


def audit_items(items: list, passages: dict) -> list:
    """Every finding for one paper, in item order (passage-level findings first)."""
    out = []
    for it in items:
        out += check_dialogue(it) + check_section_range(it) + check_options(it)
    out += check_borrowed_options(items) + check_passages(items, passages)
    return sorted(out, key=lambda f: (f[0] is not None, f[0] or 0))


def issues_for_validate(findings: list) -> list:
    """findings in tools.validate's (level, message) form; an item finding is "Q<n>: <code>: <message>" so
    tools.question_flags attaches it to that item."""
    return [(lvl, f"Q{n}: {code}: {msg}" if n is not None else f"{code}: {msg}") for n, lvl, code, msg in findings]


def items_from_parsed(parsed: dict) -> tuple[list, dict]:
    """tools.parse_transcript's output in the audit shape."""
    items = [
        {"n": q["n"], "stem": q["stem"], "options": [q["options"].get(L, "") for L in "ABCD"], "section": q.get("section"),
         "passage": q.get("passage"), "diagram": bool(q.get("diagram"))}
        for q in parsed["questions"]
    ]
    passages = {}
    for key, p in parsed["passages"].items():
        paras = p.get("paragraphs") or []
        passages[key] = {"title": p.get("title"),
                         "text": "\n\n".join(f"({para['n']}) {para['text']}" for para in paras),
                         "first_paragraph": paras[0]["n"] if paras else None}
    return items, passages


def audit_paper(paper) -> list:
    """The checks on a paper already in the database (an EsslcePaper with its questions and passages)."""
    keys = {p.id: p.passage_key for p in paper.passages}
    items = [
        {"n": q.item_no, "stem": q.stem, "options": list(q.options or []), "section": q.section,
         "passage": keys.get(q.passage_id), "diagram": bool(q.has_diagram)}
        for q in paper.questions
    ]
    passages = {}
    for p in paper.passages:
        m = re.match(r"\((\d+)\)", (p.text or "").lstrip())
        passages[p.passage_key] = {"title": p.title, "text": p.text, "first_paragraph": int(m.group(1)) if m else None}
    checked = {
        q.item_no: {f.split(":", 1)[1].strip() for f in (q.flags or []) if f.startswith(PHOTO_CHECKED + ":")}
        for q in paper.questions
    }
    return [f for f in audit_items(items, passages) if f[2] not in checked.get(f[0], ())]

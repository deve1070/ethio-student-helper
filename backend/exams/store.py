"""Database + vector-store operations for the exam bank. Each function does one step, so every step can be
reviewed before the next one runs:  load -> key/solve -> approve -> link -> index.
Nothing here guesses an answer."""

import ast
import json
import random
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import storage
from llm.client import parse_json_object
from retriever.citation import citation_for
from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload, selectinload
from utils.logging import logger

from .answer_key import has_key, key_text, single_key
from .audit import text_faults
from .identity import EXAM_KINDS, paper_key, paper_title
from .models import (
    EsslceAttempt,
    EsslceElaboration,
    EsslcePaper,
    EsslcePassage,
    EsslceQuestion,
    EsslceTopicLink,
)


# ---------------------------------------------------------------------------- load
def find_paper(db, subject, year_ec, stream="", round_="", region="", delivery_mode="", exam_kind="national", provider="",
               form=""):
    """The one paper matching these qualifiers. exam_kind always filters (national unless a pilot/model is asked for);
    the other qualifiers filter only when given."""
    q = db.query(EsslcePaper).filter(
        EsslcePaper.subject == subject, EsslcePaper.year_ec == year_ec, EsslcePaper.exam_kind == exam_kind
    )
    if provider:
        q = q.filter(EsslcePaper.provider == provider)
    if form:
        q = q.filter(EsslcePaper.form == form)
    if stream:
        q = q.filter(EsslcePaper.stream == stream)
    if round_:
        q = q.filter(EsslcePaper.round == round_)
    if region:
        q = q.filter(EsslcePaper.region == region)
    if delivery_mode:
        q = q.filter(EsslcePaper.delivery_mode == delivery_mode)
    found = q.all()
    if not found:
        raise LookupError(
            f"no {exam_kind} exam paper for {subject} {year_ec} {provider} {form} {stream} {round_} {region} {delivery_mode}".strip()
        )
    if len(found) > 1:
        # A qualifier left out means the plain paper: when the national sitting and a re-sit (round
        # "tikmt") or regional sitting share subject and year, the one with every unnamed qualifier
        # empty is the national paper. Without this, the national paper could never be selected.
        given = {"provider": provider, "form": form, "stream": stream, "round": round_, "region": region, "delivery_mode": delivery_mode}
        plain = [
            p for p in found
            if all(not getattr(p, col) for col, val in given.items() if not val)
        ]
        if len(plain) == 1:
            return plain[0]
        names = ", ".join(
            f"[provider={p.provider or '-'} form={p.form or '-'} stream={p.stream or '-'} round={p.round or '-'} region={p.region or '-'} "
            f"mode={p.delivery_mode or '-'}]"
            for p in found
        )
        raise LookupError(
            f"{len(found)} papers match ({names}); add --provider / --form / --stream / --round / --region / --delivery-mode"
        )
    return found[0]


def load_paper(
    db, folder: Path, replace: bool = False, allow_incomplete: bool = False, log=print
) -> EsslcePaper:
    """Read the files written by extract.run_extract into the exam tables. Idempotent."""
    meta = json.loads((folder / "paper.json").read_text(encoding="utf-8"))
    recs = [
        json.loads(l)
        for l in (folder / "questions.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    passages = json.loads((folder / "passages.json").read_text(encoding="utf-8"))
    if not recs:
        raise ValueError("questions.jsonl is empty - nothing to load")
    if meta.get("failed_pages") and not allow_incomplete:
        raise ValueError(
            f"pages {meta['failed_pages']} produced no transcription (passages or questions may be missing). "
            "Re-run extract, or pass --allow-incomplete if you know those pages hold nothing you need."
        )
    paper_level = [
        m
        for lvl, m in meta.get("issues", [])
        if lvl == "FAIL" and not re.match(r"Q\d+:", m)
    ]
    if paper_level and not allow_incomplete:
        raise ValueError(
            "the paper as a whole has problems: "
            + "; ".join(paper_level)
            + ". Fix transcript.txt and re-run extract, or pass --allow-incomplete to load it anyway "
            "(an incomplete paper cannot be used as a mock exam)."
        )

    key = paper_key(meta)
    existing = db.query(EsslcePaper).filter_by(**key).first()
    if existing:
        keyed = sum(1 for q in existing.questions if has_key(q))
        approved = sum(1 for q in existing.questions if q.review_status == "approved")
        if not replace:
            raise FileExistsError(
                f"paper already loaded ({len(existing.questions)} questions, {keyed} with a key, {approved} approved). "
                f"--replace deletes ALL of that (keys and approvals included) and loads the new files."
            )
        log(
            f"replacing: deleting {len(existing.questions)} questions ({keyed} keyed, {approved} approved)"
        )
        db.delete(existing)
        db.flush()

    paper = EsslcePaper(
        **key,
        title=paper_title(meta),
        sibling_booklets=meta.get("sibling_booklets"),
        year_gc=meta.get("year_gc"),
        booklet_code=meta.get("booklet_code"),
        source_file=meta.get("source_file"),
        source_sha256=meta.get("source_sha256"),
        source_dir=str(folder),
        page_count=meta.get("page_count"),
        expected_first=meta.get("expected_first", 1),
        expected_last=meta.get("expected_last"),
        duration_minutes=meta.get("duration_minutes"),
        notes=meta.get("notes") or ("; ".join(paper_level) if paper_level else None),
    )
    db.add(paper)
    db.flush()

    pid = {}
    for key, p in passages.items():
        text = "\n\n".join(f"({para['n']}) {para['text']}" for para in p["paragraphs"])
        row = EsslcePassage(
            paper_id=paper.id,
            passage_key=key,
            title=p.get("title"),
            text=text,
            source_note=p.get("source"),
        )
        db.add(row)
        db.flush()
        pid[key] = row.id

    for r in recs:
        opts = r["options"]
        db.add(
            EsslceQuestion(
                paper_id=paper.id,
                item_no=r["item_no"],
                part=r.get("part"),
                section=r.get("section"),
                stem=r["stem"],
                options=opts,
                underlined=r.get("underlined") or [],
                passage_id=pid.get(r.get("passage_key")),
                printed_page=r.get("printed_page"),
                has_diagram=bool(r.get("has_diagram")),
                diagram_note=r.get("diagram_note"),
                review_status="needs_key",
                flags=r.get("flags") or [],
            )
        )
    db.commit()
    log(
        f"loaded {paper.title}: {len(recs)} questions, {len(passages)} passages "
        f"({sum(1 for r in recs if r.get('flags'))} flagged)"
    )
    return paper


# ---------------------------------------------------------------------------- key
def read_key_file(path: Path) -> dict:
    """{item number: 'A'..'D'} from .json ({"1": "A"} or [{"item": 1, "answer": "A"}]) or any text/CSV with 'number letter' pairs."""
    raw = Path(path).read_text(encoding="utf-8")
    if str(path).lower().endswith(".json"):
        data = json.loads(raw)
        if isinstance(data, dict):
            return {int(k): str(v).strip().upper() for k, v in data.items()}
        return {
            int(d.get("item") or d.get("item_no") or d["number"]): str(d["answer"])
            .strip()
            .upper()
            for d in data
        }
    pairs = re.findall(r"(?<!\d)(\d{1,3})\s*[.):,;_\-\s]\s*([A-Za-z])(?![A-Za-z])", raw)  # "3_ D" is a typed "3- D"
    key, conflicts = {}, set()
    for n, letter in pairs:
        n, letter = int(n), letter.upper()
        if n in key and key[n] != letter:
            conflicts.add(n)
        key[n] = letter
    if conflicts:
        raise ValueError(
            f"the key file gives different answers for item(s) {sorted(conflicts)}"
        )
    return key


def attach_key(db, paper: EsslcePaper, key: dict, log=print) -> dict:
    """Attach answers from a REAL key. A letter that is not among the options, or a number the paper does not have,
    is reported and skipped. Keyed questions go to 'needs_review' (a person approves them).

    The source follows the paper: a national paper's key is EAES's ('official_key'); a pilot or model paper's key
    is its publisher's ('publisher_key'), which solve_paper checks with both solvers and never calls official."""
    source = "official_key" if paper.exam_kind == "national" else "publisher_key"
    by_no = {q.item_no: q for q in paper.questions}
    problems, set_n = [], 0
    for n, letter in sorted(key.items()):
        q = by_no.get(n)
        if q is None:
            problems.append(f"key has item {n}, the paper does not")
            continue
        if letter not in "ABCD" or len(letter) != 1:
            problems.append(f"item {n}: {letter!r} is not A-D")
            continue
        if q.printed_issue:
            problems.append(f"item {n}: printed question is faulty ({q.printed_issue['kind']}); its key is kept as recorded")
            continue
        new_index = "ABCD".index(letter)
        if (
            q.review_status == "approved"
            and q.answer_index is not None
            and q.answer_index != new_index
        ):
            q.review_status, q.reviewed_by, q.reviewed_at = (
                "needs_review",
                None,
                None,
            )  # the approved answer just changed
            problems.append(
                f"item {n}: key changed from {'ABCD'[q.answer_index]} to {letter}; approval withdrawn, review it again"
            )
        q.answer_index = new_index
        q.answer_source = source
        if q.review_status in ("needs_key", "needs_review"):
            q.review_status = "needs_review"
        set_n += 1
    missing = sorted(
        n for n, q in by_no.items() if not has_key(q)
    )  # no usable key: absent OR an invalid letter
    db.commit()
    log(f"key attached to {set_n} questions; {len(missing)} without a key")
    return {"attached": set_n, "missing": missing, "problems": problems}


# ---------------------------------------------------------------------------- review
def approve(db, paper: EsslcePaper, items=None, all_clean=False, who: str = "") -> int:
    """items: item numbers to approve. all_clean: every keyed question with NO flags, except publisher keys, which
    only solve_paper's two solvers approve in bulk (a person still approves one by naming its item).
    A question without a key can never be approved."""
    n = 0
    for q in paper.questions:
        wanted = (items and q.item_no in items) or (
            all_clean and not (q.flags or []) and q.answer_source != "publisher_key")
        if not wanted:
            continue
        if not has_key(q):
            continue
        q.review_status, q.reviewed_by, q.reviewed_at = (
            "approved",
            who or None,
            datetime.utcnow(),
        )
        n += 1
    db.commit()
    return n


# ---------------------------------------------------------------------------- topic links (suggestions)
def retrieve_cross_grade(
    store, query, subject, grades=(9, 10, 11, 12), k_per_grade=3, final_k=6, margin=0.2
):
    """Search each grade separately so a topic taught in four books shows up in each, then keep the best per
    grade (if close to the overall best) and fill with the best of the rest. Same idea as retrieval/cross_grade_retrieval."""
    hits = []
    for g in grades:
        flt = {"$and": [{"subject": subject}, {"grade": g}]}
        for doc, dist in store.similarity_search_with_score(
            query, k=k_per_grade, filter=flt
        ):
            hits.append((float(dist), g, doc))
    hits.sort(key=lambda h: h[0])
    if not hits:
        return []
    best, chosen, seen = hits[0][0], [], set()
    firsts = {}
    for h in hits:
        firsts.setdefault(h[1], h)
    for g in sorted(firsts):
        if firsts[g][0] - best <= margin:
            chosen.append(firsts[g])
            seen.add(id(firsts[g]))
    for h in hits:
        if len(chosen) >= final_k:
            break
        if id(h) not in seen:
            chosen.append(h)
            seen.add(id(h))
    return sorted(chosen[:final_k], key=lambda h: (h[1], h[0]))


def link_query(q: EsslceQuestion) -> str:
    stem = (q.stem or "").strip()
    if len(stem) < 25 or stem.startswith("(instructions)"):
        stem = f"{q.section or ''} {' '.join(q.options or [])}"
    prefix = f"{q.passage.title}. " if q.passage is not None and q.passage.title else ""
    return (prefix + stem)[:600]


def link_topics(
    db, paper: EsslcePaper, store, grades=(9, 10, 11, 12), per_question=6, log=print
) -> dict:
    """Store the textbook chunks that look related to each question. SUGGESTIONS with their distance - not
    provenance. Skipped entirely for ESSLCE_SKILL_STRAND_SUBJECTS (English, SAT): best_unit() ignores any
    link for these subjects regardless (they're categorized by skill_strand() instead), so running the
    retrieval here would only store suggestions nothing ever reads."""
    if paper.subject in ESSLCE_SKILL_STRAND_SUBJECTS:
        log(f"skipped linking - {paper.subject} is organized by skill strand, not textbook chapter")
        return {"links": 0}
    total = 0
    for q in paper.questions:
        db.query(EsslceTopicLink).filter(
            EsslceTopicLink.question_id == q.id, EsslceTopicLink.verified.is_(False)
        ).delete()
        found = retrieve_cross_grade(
            store, link_query(q), paper.subject, grades, final_k=per_question
        )
        for rank, (dist, g, doc) in enumerate(found, 1):
            md = doc.metadata or {}
            db.add(
                EsslceTopicLink(
                    question_id=q.id,
                    rank=rank,
                    score=dist,
                    textbook_id=str(md["textbook_id"])
                    if md.get("textbook_id")
                    else None,
                    vector_id=md.get("vector_id"),
                    grade=g,
                    unit=md.get("unit"),
                    section=md.get("section"),
                )
            )
            total += 1
    db.commit()
    log(f"{total} suggested links for {len(paper.questions)} questions")
    return {"links": total}


# ---------------------------------------------------------------------------- calculation subjects: code-executed derivation
# Lives in config.constants now (no longer ESSLCE-exclusive knowledge - Study Notes needs it too).
from config.constants import (  # noqa: E402
    CALCULATION_SUBJECTS,
    COMMON_SUBJECTS,
    ESSLCE_SKILL_STRAND_SUBJECTS,
    NATURAL_ONLY_SUBJECTS,
    SOCIAL_ONLY_SUBJECTS,
    STREAM_PARTITIONED_SUBJECTS,
)

DERIVE_PROMPT = """You are given one multiple-choice question from an Ethiopian Grade 12 national exam \
(ESSLCE) that requires a calculation or symbolic derivation, not a fact lookup.

Question: {question}
Options:
{options}

Solve it step by step. In latex_solution, refer to options by their printed LETTER (A, B, C, D) exactly as \
shown above - never by a number or position. Write each step as a plain prose sentence, with ONLY the actual \
formula/computation as LaTeX in \\\\[...\\\\] on its own line - never a whole step's sentence wrapped in \
\\\\text{{}}, and never multiple steps combined into one \\\\begin{{aligned}} block. Then reply with ONLY a \
JSON object, no other text:
{{"answer_index": 0,
  "latex_solution": "a full step-by-step derivation, one or more \\\\[...\\\\] blocks for the formulas only",
  "verification_code": "a short Python script, using ONLY sympy/math/fractions, that independently computes \
the final result and prints ONLY that result on its last line, formatted exactly like the matching option's \
printed text (e.g. a fraction as '7/3', not a decimal)"}}

answer_index is the option's 0-3 POSITION (A=0, B=1, C=2, D=3) - only used internally, never write this \
number in latex_solution itself.

If you cannot determine the answer with real confidence, or this question is not actually a single computable \
value (e.g. a conceptual or true/false question about a graph's properties), reply with answer_index -1 and \
null for the other two fields - it will be solved a different way, not guessed here."""

# Defense in depth, not a full sandbox: paired with subprocess isolation, a timeout, cleared environment, and
# resource limits in run_verification_code. The code's source is our own chosen LLM, not an arbitrary public
# user, but it is still untrusted input and is never exec()'d in-process.
_ALLOWED_MODULES = {"sympy", "math", "fractions"}
_FORBIDDEN_NAMES = {
    "open", "eval", "exec", "compile", "__import__", "os", "sys", "subprocess", "socket",
    "input", "getattr", "setattr", "vars", "globals", "locals", "delattr", "memoryview", "breakpoint",
}


def _code_is_safe(code: str) -> bool:
    """Static allowlist check run BEFORE any untrusted code is executed: only sympy/math/fractions may be
    imported, and no file/process/network/introspection primitive may even be referenced."""
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] not in _ALLOWED_MODULES for alias in node.names):
                return False
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in _ALLOWED_MODULES:
                return False
        elif isinstance(node, ast.Name) and node.id in _FORBIDDEN_NAMES:
            return False
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return False
    return True


def run_verification_code(code: str, timeout: float = 5.0) -> str | None:
    """Actually EXECUTES the LLM's derivation code in a separate process (never exec() in-process) and
    returns its last line of stdout, or None if it fails the static safety check, errors, times out, or
    prints nothing. The answer is trusted only if this independently matches a printed option - never on
    the LLM's say-so alone."""
    if not _code_is_safe(code):
        return None
    kwargs = {}
    try:
        import resource

        def _limit():
            resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
            resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))

        kwargs["preexec_fn"] = _limit
    except ImportError:  # pragma: no cover - resource is POSIX-only
        pass
    try:
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True, text=True, timeout=timeout, env={}, **kwargs,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if result.returncode != 0:
        return None
    lines = [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]
    return lines[-1] if lines else None


# An LLM's raw JSON output sometimes double-escapes a backslash before a newline it meant to write (JSON
# text "\\n" decodes to the literal characters backslash+n, not an actual newline) - seen once in real
# output (exams/latex_render.py has the same fix, for the same reason, applied again at render time as a
# second line of defense). A real LaTeX command starting "\n" (\neq, \nabla, ...) is always followed by
# more letters, so this never touches one.
_DOUBLE_ESCAPED_NEWLINE = re.compile(r"\\n(?![a-zA-Z])")


def _clean_latex(text: str) -> str:
    return _DOUBLE_ESCAPED_NEWLINE.sub("\n", text)


def _normalize_math_text(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _results_match(computed: str, option_text: str) -> bool:
    if _normalize_math_text(computed) == _normalize_math_text(option_text):
        return True
    try:
        import sympy

        return sympy.simplify(sympy.sympify(computed) - sympy.sympify(option_text)) == 0
    except Exception:  # noqa: BLE001 - option text is often not a bare math expression at all
        return False


def solve_question_calculation(llm, q: EsslceQuestion) -> dict:
    """For a calculation subject: the LLM writes a step-by-step LaTeX solution AND independent verification
    code; the code is actually run, and the answer is trusted only if its computed result matches the
    claimed option's printed text - not just that the LLM says so. Unresolved if the code is unsafe, fails,
    or its result doesn't match any claimed option (including when the question isn't really computational)."""
    unresolved = {"resolved": False}
    options = q.options or []
    options_listing = "\n".join(f"{L}) {opt}" for L, opt in zip("ABCD", options))
    prompt = DERIVE_PROMPT.format(question=q.stem, options=options_listing)
    raw = (
        llm.chat(messages=[{"role": "user", "content": prompt}])["choices"][0]["message"]["content"] or ""
    ).strip()
    data = parse_json_object(raw)
    if not data or not isinstance(data.get("answer_index"), int) or data["answer_index"] == -1:
        return unresolved

    idx, code, latex = data["answer_index"], data.get("verification_code"), data.get("latex_solution")
    if (
        isinstance(idx, bool)
        or not (0 <= idx < len(options))
        or not isinstance(code, str)
        or not isinstance(latex, str)
    ):
        return unresolved

    computed = run_verification_code(code)
    if computed is None or not _results_match(computed, options[idx]):
        return unresolved

    return {
        "resolved": True,
        "answer_index": idx,
        "explanation": _clean_latex(latex.strip()),
        "verification_code": code.strip(),
        "verification_output": computed,
    }


# ---------------------------------------------------------------------------- AI-derived answers
SOLVE_PROMPT = """You are given one multiple-choice question from an Ethiopian Grade 12 national exam (ESSLCE), \
and several numbered excerpts that might contain the answer (either Grade 9-12 textbook passages, or - for a \
reading-comprehension item - the passage the question is actually about).

Question: {question}
Options:
{options}

Excerpts:
{context}

Using ONLY the excerpts above: if exactly one excerpt clearly supports one option as correct, reply with that \
option's index (0-3), which excerpt number it came from, a 1-2 sentence explanation, and a supporting_quote copied \
character-for-character from that excerpt. If the excerpts do not let you determine the answer with real \
confidence, reply with answer_index -1 and null for the other fields - a wrong guess here is worse than no answer \
at all.

The explanation is shown directly to a student who only ever sees the lettered options above (A/B/C/D) and \
never sees these numbered excerpts at all. So in explanation: refer to the chosen option by its printed \
LETTER, never by a number or position; and state the fact directly (e.g. "Neon is a noble gas") rather than \
citing it as coming from a numbered excerpt (never write phrases like "Excerpt [2] states" or "excerpt 1 \
says" - the student has no idea what that means). Write it as plain prose; if a formula or chemical/\
mathematical notation genuinely needs showing, write only that notation as inline LaTeX \\( ... \\), never a \
\\begin{{aligned}} block or a sentence wrapped in \\text{{}}.

Reply with ONLY a JSON object, no other text:
{{"answer_index": 0, "source_index": 0, "explanation": "...", "supporting_quote": "..."}}"""


def solve_query(q: EsslceQuestion) -> str:
    return link_query(q)


def solve_question(
    llm, tb_store, paper: EsslcePaper, q: EsslceQuestion, grades=(9, 10, 11, 12), k=6
) -> dict:
    """Grounds a question and asks the LLM to pick an answer, trusting it only if its supporting_quote actually
    appears in the cited excerpt (practice.validate.quote_in_passage - the same trust gate the practice engine
    already uses). A reading-passage question is self-contained: it is grounded against its OWN passage text,
    not the textbook corpus. For a calculation subject, a code-executed derivation (solve_question_calculation)
    is tried FIRST - grounding doesn't apply to a derived numeric answer; this path is the fallback for
    whatever that one doesn't resolve (including every question in a non-calculation subject). Never raises,
    never guesses past what the evidence supports."""
    if paper.subject in CALCULATION_SUBJECTS:
        calc = solve_question_calculation(llm, q)
        if calc["resolved"]:
            return calc

    from practice.validate import quote_in_passage

    unresolved = {"resolved": False}
    if q.passage is not None:
        excerpts = [q.passage.text]
    else:
        hits = retrieve_cross_grade(tb_store, solve_query(q), paper.subject, grades, final_k=k)
        if not hits:
            return unresolved
        excerpts = [doc.page_content for _, _, doc in hits]

    options_listing = "\n".join(f"{L}) {opt}" for L, opt in zip("ABCD", q.options or []))
    context = "\n\n".join(f"[{i}] {text}" for i, text in enumerate(excerpts))
    prompt = SOLVE_PROMPT.format(question=q.stem, options=options_listing, context=context)
    raw = (
        llm.chat(messages=[{"role": "user", "content": prompt}])["choices"][0]["message"][
            "content"
        ]
        or ""
    ).strip()
    data = parse_json_object(raw)
    if not data or not isinstance(data.get("answer_index"), int) or data["answer_index"] == -1:
        return unresolved

    idx, src_idx = data["answer_index"], data.get("source_index")
    if (
        isinstance(idx, bool)
        or not (0 <= idx <= 3)
        or not isinstance(src_idx, int)
        or not (0 <= src_idx < len(excerpts))
    ):
        return unresolved

    quote = data.get("supporting_quote")
    if not isinstance(quote, str) or not quote_in_passage(quote, excerpts[src_idx]):
        return unresolved

    return {
        "resolved": True,
        "answer_index": idx,
        "explanation": (data.get("explanation") or "").strip() or None,
        "supporting_quote": quote.strip(),
    }


def solve_question_crosschecked(
    llm_primary, llm_secondary, tb_store, paper: EsslcePaper, q: EsslceQuestion,
    grades=(9, 10, 11, 12), k=6,
) -> dict:
    """solve_question, plus an independent second opinion from a DIFFERENT model
    (llm_secondary - in practice llm/gemini_client.py's GeminiLLMClient, cross-checking
    llm/client.py's Groq-backed LLMClient), asked blind - it never sees the primary's
    chosen answer, quote or code, so it cannot just echo it back. The secondary call
    goes through the exact same solve_question (or, for a calculation subject,
    solve_question_calculation inside it) as the primary, so it has to pass the exact
    same grounding/code-execution gate independently, not a weaker check.

    Why this matters: solve_question already refuses to guess past what its own
    evidence supports, but it is still only one model's reading of that evidence - a
    verbatim quote can still be real but not actually entail the chosen option, and a
    verification script can still be written to (incorrectly) confirm its own author's
    conceptual mistake. A second, differently-trained model solving the same question
    from scratch is far less likely to share the same blind spot.

    Returns the primary's result dict (unchanged) plus:
      cross_checked          True iff the secondary call actually ran and resolved -
                              NOT the same as "disagreed": a secondary failure (model
                              unreachable, rate-limited past its own retries) leaves
                              this False, so a down/exhausted second model can never
                              look like a disagreement.
      agreement               True iff cross_checked and both answer_index values match.
      secondary_answer_index  the secondary's answer, only set when it disagreed (so a
                              reviewer sees both candidates without re-running anything).
    Never raises: a secondary-call exception is caught and treated as cross_checked=False,
    exactly like "the secondary couldn't be reached" rather than "the secondary disagreed."
    """
    primary = solve_question(llm_primary, tb_store, paper, q, grades, k)
    if not primary["resolved"]:
        return {**primary, "cross_checked": False, "agreement": False}
    try:
        secondary = solve_question(llm_secondary, tb_store, paper, q, grades, k)
    except Exception as e:  # noqa: BLE001 - "secondary unavailable", never "secondary disagreed"
        logger.warning(f"cross-check secondary call failed for question {q.id}: {e}")
        return {**primary, "cross_checked": False, "agreement": False}
    if not secondary["resolved"]:
        return {**primary, "cross_checked": False, "agreement": False}
    agreement = secondary["answer_index"] == primary["answer_index"]
    out = {**primary, "cross_checked": True, "agreement": agreement}
    if not agreement:
        out["secondary_answer_index"] = secondary["answer_index"]
    return out


def solve_paper(
    db, paper: EsslcePaper, llm, llm_secondary, tb_store, grades=(9, 10, 11, 12), log=print,
    only_unanswered: bool = False,
) -> dict:
    """AI-proposes an answer for every question that doesn't already have a REAL answer (never overwrites
    answer_source 'official_key' or 'manual'), cross-checked against an independent second model
    (solve_question_crosschecked). When both models agree, there is no teacher to ever run `approve` for
    an AI-derived answer, so full agreement IS the approval: review_status goes straight to 'approved',
    reviewed_by='ai_crosscheck'. Any other outcome (disagreement, or the secondary couldn't be reached)
    falls back to exactly the old behavior - needs_review, waiting for a human `approve` - never guessed
    into approval. Mirrors attach_key: if an already-approved question's answer changes, its approval is
    withdrawn.

    Commits after EVERY question, not once at the end: a run over a large paper holds one DB session
    open for as long as its slowest LLM call multiplied by its question count (confirmed live: a 100-
    question paper's connection was dropped by the server mid-run - psycopg2.OperationalError, "Connection
    timed out" - and a single final commit would have discarded every question already solved, not just
    the ones left). Committing per question means a dropped connection only costs the questions after the
    drop; re-running `solve` afterward still re-checks every ai_derived question, approved or not - an
    approval is only ever as good as its last cross-check, and this is the only path that can withdraw a
    stale one (see the "Mirrors attach_key" note above), so a resume after a dropped connection costs real
    LLM calls on top of the questions actually left, not just free to retry.

    only_unanswered: solve only questions with no answer yet (answer_index NULL), and AI answers whose cross-check
    never ran (cross_check_status NULL: the second model was down when they were solved), leaving every
    cross-checked AI answer exactly as it is - for filling gaps without re-checking what is already checked."""
    solved, unresolved_n, withdrawn, auto_approved, errored = 0, 0, 0, 0, 0
    key_agreed, key_disputed = 0, []
    for q in paper.questions:
        if q.answer_source in ("official_key", "manual"):
            continue
        if q.answer_source == "publisher_key":
            if only_unanswered and q.review_status == "approved":
                continue
            try:
                result = solve_question_crosschecked(llm, llm_secondary, tb_store, paper, q, grades)
            except Exception as e:  # noqa: BLE001 - as below: one question's provider failure never stops the paper
                errored += 1
                log(f"question {q.id} errored, skipped: {e}")
                continue
            if _check_publisher_key(q, result):
                key_agreed += 1
            else:
                key_disputed.append(q.item_no)
            db.commit()
            continue
        if only_unanswered and has_key(q) and not (q.answer_source == "ai_derived" and q.cross_check_status is None):
            continue
        # solve_question_crosschecked already isolates a SECONDARY-call exception (treats it as
        # "couldn't cross-check", never raises) - this isolates the PRIMARY call's own exception the
        # same way, so one question's malformed model output or exhausted quota (groq.BadRequestError,
        # LLMUnavailableError, ...) skips just that question instead of losing every other question in
        # the paper. Confirmed live: one unparseable English reading-comprehension item aborted all 73
        # questions of that paper before this fix.
        try:
            result = solve_question_crosschecked(llm, llm_secondary, tb_store, paper, q, grades)
        except Exception as e:  # noqa: BLE001 - genuinely any provider failure, never fatal to the paper
            errored += 1
            log(f"question {q.id} errored, skipped: {e}")
            continue
        if not result["resolved"]:
            unresolved_n += 1
            continue
        new_index = result["answer_index"]
        if (
            q.review_status == "approved"
            and q.answer_index is not None
            and q.answer_index != new_index
        ):
            q.review_status, q.reviewed_by, q.reviewed_at = "needs_review", None, None
            withdrawn += 1
        q.answer_index = new_index
        q.answer_source = "ai_derived"
        q.explanation = result["explanation"]
        # Only one of these two is ever populated, depending on which path resolved this question
        # (solve_question_calculation vs the textbook-grounded path) - the other stays/becomes None.
        q.supporting_quote = result.get("supporting_quote")
        q.verification_code = result.get("verification_code")
        q.verification_output = result.get("verification_output")
        q.cross_check_status = "agreed" if result["agreement"] else (
            "disagreed" if result["cross_checked"] else None
        )
        q.cross_check_secondary_answer = result.get("secondary_answer_index")
        if result["agreement"] and not text_faults(q.flags):
            q.review_status, q.reviewed_by, q.reviewed_at = "approved", "ai_crosscheck", datetime.utcnow()
            auto_approved += 1
        elif q.review_status in ("needs_key", "needs_review"):
            # also where two solvers agree on a question whose text is known to be wrong (a lost option, a figure
            # nobody transcribed): their agreement says nothing about the printed question, so a person checks first
            q.review_status = "needs_review"
        solved += 1
        db.commit()
    log(
        f"solved {solved} question(s) ({auto_approved} auto-approved by cross-check agreement), "
        f"{unresolved_n} left unresolved, {withdrawn} approval(s) withdrawn, {errored} errored"
        + (f"; publisher key confirmed by both solvers on {key_agreed}, disputed on {len(key_disputed)}: {key_disputed}"
           if key_agreed or key_disputed else "")
    )
    return {
        "solved": solved, "unresolved": unresolved_n, "withdrawn": withdrawn,
        "auto_approved": auto_approved, "errored": errored,
        "key_agreed": key_agreed, "key_disputed": key_disputed,
    }


def _check_publisher_key(q: EsslceQuestion, result: dict) -> bool:
    """A publisher key is served only when both solvers independently reach it, on a question with no known fault in
    its text (audit.text_faults). The key letter is never replaced here: a dispute holds the question back
    (needs_review) for a person to decide, with the solvers' answer kept in cross_check_secondary_answer, and so does
    a confirmed key on a question whose text has a known fault. Returns True when the key was confirmed."""
    confirmed = bool(result.get("resolved") and result.get("agreement") and result["answer_index"] == q.answer_index)
    if confirmed:
        q.explanation = result["explanation"]
        q.supporting_quote = result.get("supporting_quote")
        q.verification_code = result.get("verification_code")
        q.verification_output = result.get("verification_output")
        q.cross_check_status, q.cross_check_secondary_answer = "agreed", None
        if text_faults(q.flags):
            q.review_status, q.reviewed_by, q.reviewed_at = "needs_review", None, None
        else:
            q.review_status, q.reviewed_by, q.reviewed_at = "approved", "key_crosscheck", datetime.utcnow()
        return True
    q.cross_check_status = "disagreed"
    q.cross_check_secondary_answer = result.get("answer_index") if result.get("resolved") else None
    q.review_status, q.reviewed_by, q.reviewed_at = "needs_review", None, None
    return False


# ---------------------------------------------------------------------------- on-demand elaboration
# "I still don't get it, explain more" - a deeper, on-demand explanation. Cached per QUESTION (not per
# student) in EsslceElaboration: the first request generates it, every later request for the same
# question is free and instant. The LLM has real freedom in HOW it explains (structure, analogies, a
# worked example) - the constraint is WHAT it's allowed to assert: for a grounded subject, every factual
# claim still needs a verbatim quote from the retrieved textbook excerpts (same gate as solve_question);
# for a calculation subject, a fresh similar example is generated and its OWN stated answer is checked
# against independently-executed code, the same trust gate as solve_question_calculation.
ELABORATE_GROUNDED_PROMPT = """A student found this ESSLCE question difficult and wants it explained more \
deeply.

Question: {question}
Options:
{options}
Correct answer: {correct}

Using ONLY the excerpts below, write an explanation covering ALL of the following:
1. Explain the underlying concept the excerpts describe, in whatever way is clearest for a student - you \
have full freedom in HOW (structure, analogy), but every factual claim must be grounded in these excerpts.
2. Give one worked example or illustration of the concept, different from the question itself.
3. Explain why the correct option is correct.
4. For EACH of the other three options, explain specifically why it is incorrect - not just "it's wrong", \
but what misunderstanding or error it reflects.

You have full freedom in HOW you explain, but at least one verbatim quote from the excerpts must ground \
part 1 (the core concept) - part 2-4 can reason from that same grounded concept without needing their own \
separate quotes.

The student only ever sees the lettered options above (A/B/C/D) and never sees these numbered excerpts at \
all. So in explanation: refer to options by their printed LETTER, never by a number; and state facts \
directly rather than citing a numbered excerpt (never write "Excerpt [2] states" or similar - the student \
has no idea what that means).

Write the four parts above as plain prose sentences, in normal paragraphs - NOT as a LaTeX \\begin{{aligned}} \
block, and never with a whole sentence wrapped in \\text{{}}. When a step genuinely needs a formula or \
chemical/mathematical notation, write ONLY that notation as LaTeX - \\( ... \\) inline within a sentence, or \
\\[ ... \\] on its own line for a standalone formula - and keep the surrounding explanation as ordinary text \
around it, e.g. "the monomer is \\(\\text{{CH}}_2{{=}}\\text{{CHCl}}\\), i.e. vinyl chloride" rather than a \
multi-line derivation block.

Excerpts:
{context}

Reply with ONLY a JSON object, no other text:
{{"explanation": "...", "source_index": 0, "supporting_quote": "..."}}
If the excerpts don't actually let you ground the core concept, reply \
{{"explanation": null, "source_index": null, "supporting_quote": null}} - no explanation is better than an \
ungrounded one."""

ELABORATE_CALC_PROMPT = """A student found this ESSLCE question difficult and wants to see how to arrive at the \
correct answer for THIS EXACT question - not a similar or substitute problem.

Question: {question}
Options:
{options}
The correct answer is {correct_letter}) {correct}.

Write a full step-by-step derivation, using this question's own numbers throughout, that arrives at {correct_letter}. \
Write latex_solution as plain prose sentences describing each step, with ONLY the actual formula/computation \
of each step as LaTeX - \\( ... \\) inline within a sentence, or \\[ ... \\] on its own line for a standalone \
formula - never a whole step wrapped in \\text{{}}, and never a \\begin{{aligned}} block spanning multiple steps.

Reply with ONLY a JSON object, no other text:
{{"latex_solution": "a full step-by-step derivation of THIS question, ending in {correct_letter}) {correct}",
  "verification_code": "a short Python script, using ONLY sympy/math/fractions, that independently computes \
this question's own answer from its own given numbers and prints ONLY that result on its last line, formatted \
exactly like the correct option's printed text (e.g. a fraction as '7/3', not a decimal)"}}

If you cannot actually derive {correct_letter}) {correct} from this question's own numbers - for instance if the \
question turns out not to be a single computable value - reply {{"latex_solution": null, "verification_code": null}} \
instead of forcing a derivation to match an answer you can't actually reach."""


def elaborate_grounded(
    db, llm, tb_store, paper: EsslcePaper, q: EsslceQuestion, grades=(9, 10, 11, 12), k=6
) -> dict:
    """Textbook-grounded deeper explanation - same retrieval and quote-verification gate as solve_question's
    grounded path, but free-form prose instead of picking one of the 4 options. Also resolves a structured
    citation (see retriever.citation.citation_for) for the excerpt the explanation actually grounds on."""
    from practice.validate import quote_in_passage

    unresolved = {"resolved": False}
    if q.passage is not None:
        excerpts, vector_ids = [q.passage.text], [None]  # the exam's own passage, not a textbook chunk
    else:
        hits = retrieve_cross_grade(tb_store, solve_query(q), paper.subject, grades, final_k=k)
        if not hits:
            return unresolved
        excerpts = [doc.page_content for _, _, doc in hits]
        vector_ids = [(doc.metadata or {}).get("vector_id") for _, _, doc in hits]

    options_listing = "\n".join(f"{L}) {opt}" for L, opt in zip("ABCD", q.options or []))
    correct = key_text(q)
    context = "\n\n".join(f"[{i}] {text}" for i, text in enumerate(excerpts))
    prompt = ELABORATE_GROUNDED_PROMPT.format(
        question=q.stem, options=options_listing, correct=correct, context=context
    )
    raw = (
        llm.chat(messages=[{"role": "user", "content": prompt}])["choices"][0]["message"]["content"] or ""
    ).strip()
    data = parse_json_object(raw)
    if not data or not data.get("explanation"):
        return unresolved

    src_idx, quote = data.get("source_index"), data.get("supporting_quote")
    if not isinstance(src_idx, int) or not (0 <= src_idx < len(excerpts)):
        return unresolved
    if not isinstance(quote, str) or not quote_in_passage(quote, excerpts[src_idx]):
        return unresolved

    return {
        "resolved": True,
        "content": data["explanation"].strip(),
        "is_calculation": False,
        "citation": citation_for(db, vector_ids[src_idx]),
    }


def elaborate_calculation(llm, q: EsslceQuestion) -> dict:
    """A step-by-step derivation of THIS question (not a substitute example) for a calculation subject -
    verified the same way solve_question_calculation verifies the original: the code is actually executed,
    and the derivation is trusted only if its computed result matches the question's own already-keyed
    correct option, not just that the LLM says so. A question reaching this function is always already
    `eligible()` (the /elaborate route 404s otherwise). A printed_issue question has no single correct
    option to check the derivation against, so it is never resolved here."""
    unresolved = {"resolved": False}
    key = single_key(q)  # a derivation is checked against ONE correct value; a printed_issue question has none
    if not isinstance(key, int) or not (0 <= key < len(q.options or [])):
        return unresolved
    options = q.options or []
    options_listing = "\n".join(f"{L}) {opt}" for L, opt in zip("ABCD", options))
    correct_letter = "ABCD"[key]
    correct = options[key]
    prompt = ELABORATE_CALC_PROMPT.format(
        question=q.stem, options=options_listing, correct_letter=correct_letter, correct=correct
    )
    raw = (
        llm.chat(messages=[{"role": "user", "content": prompt}])["choices"][0]["message"]["content"] or ""
    ).strip()
    data = parse_json_object(raw)
    if not data:
        return unresolved

    latex, code = data.get("latex_solution"), data.get("verification_code")
    if not all(isinstance(x, str) and x.strip() for x in (latex, code)):
        return unresolved

    computed = run_verification_code(code)
    if computed is None or not _results_match(computed, correct):
        return unresolved

    return {"resolved": True, "content": _clean_latex(latex.strip()), "is_calculation": True}


def elaborate_question(
    db, llm, tb_store, paper: EsslcePaper, q: EsslceQuestion, grades=(9, 10, 11, 12)
) -> dict:
    if paper.subject in CALCULATION_SUBJECTS:
        calc = elaborate_calculation(llm, q)
        if calc["resolved"]:
            return calc
    return elaborate_grounded(db, llm, tb_store, paper, q, grades)


def get_or_create_elaboration(db, llm, tb_store, paper: EsslcePaper, q: EsslceQuestion) -> EsslceElaboration | None:
    """The cache lookup + generate-on-miss entry point every caller should use - never call
    elaborate_question directly from a route, or every request becomes a fresh (slow, costly) LLM call."""
    existing = db.query(EsslceElaboration).filter(EsslceElaboration.question_id == q.id).one_or_none()
    if existing is not None:
        return existing

    result = elaborate_question(db, llm, tb_store, paper, q)
    if not result["resolved"]:
        return None
    row = EsslceElaboration(
        question_id=q.id,
        content=result["content"],
        is_calculation=result["is_calculation"],
        citation=result.get("citation"),
    )
    db.add(row)
    db.commit()
    return row


ASK_PROMPT = """You are helping an Ethiopian Grade 12 student understand ONE specific ESSLCE exam question - \
stay strictly within the context below. If the student asks something this context genuinely cannot answer, \
say plainly that you don't have enough grounded information for that, rather than inventing facts. Never \
state a textbook page or section number unless it is explicitly given to you below.

Question: {question}
Options:
{options}
Correct answer: {correct}
{context_block}

Refer to options by their printed LETTER (A-D), never by a number or "excerpt N". Keep replies focused and \
concise - the student is reading this on a phone. Write in plain prose - if you need to show a formula or \
chemical/mathematical notation, use \\( ... \\) inline within a sentence (or \\[ ... \\] only for a formula \
standing on its own line), never a \\begin{{aligned}} block and never a whole sentence wrapped in \\text{{}}."""


def ask_about_question(llm, q: EsslceQuestion, elaboration: EsslceElaboration | None, history: list, message: str) -> str:
    """A follow-up conversation about one question, grounded in its own content plus whatever's already
    resolved for it (the cached elaboration's explanation and citation) - NOT re-verified per message the
    way solve/elaborate's core claims are (a hard quote-verification gate isn't practical for open-ended
    dialogue). This is a softer, PROMPT-LEVEL grounding only: the model is instructed to decline rather
    than invent when asked something outside this context, but unlike quote_in_passage that instruction is
    never independently checked. Every call here is a fresh, uncached LLM call - unlike /elaborate, there
    is no per-question caching for conversation turns, so this is the more expensive path per use."""
    options_listing = "\n".join(f"{L}) {opt}" for L, opt in zip("ABCD", q.options or []))
    correct = key_text(q)
    context_lines = []
    if elaboration is not None:
        context_lines.append(f"Prepared explanation: {elaboration.content}")
        c = elaboration.citation
        if c:
            page = (
                f"p.{c['page_start']}"
                + (f"-{c['page_end']}" if c.get("page_end") and c["page_end"] != c["page_start"] else "")
                if c.get("page_start")
                else None
            )
            parts = [c["textbook"], f"Grade {c['grade']}", c.get("unit_or_chapter"), c.get("section"), page]
            context_lines.append("Source: " + ", ".join(p for p in parts if p))
    system_prompt = ASK_PROMPT.format(
        question=q.stem, options=options_listing, correct=correct, context_block="\n".join(context_lines)
    )
    messages = [{"role": "system", "content": system_prompt}] + list(history) + [
        {"role": "user", "content": message}
    ]
    return (llm.chat(messages=messages)["choices"][0]["message"]["content"] or "").strip()


# ---------------------------------------------------------------------------- index
def embed_text(paper: EsslcePaper, q: EsslceQuestion) -> str:
    """Only what the question SAYS (passage title, stem, options). The paper, year and item number go into the
    vector's metadata: put in the text they would pull every question of one paper towards each other and away from
    a student's own wording, which is what matching a typed or photographed question needs."""
    opts = "\n".join(f"{k}. {t}" for k, t in zip("ABCD", q.options or []))
    passage = (
        f"{q.passage.title}\n" if q.passage is not None and q.passage.title else ""
    )
    return f"{passage}{q.stem}\n{opts}"


def index_questions(
    db, paper: EsslcePaper, store, include_unreviewed: bool = False, log=print
) -> int:
    """Embed APPROVED questions (or all, with include_unreviewed) into the exam collection - never the textbook one.
    Ids are deterministic (exam-<question id>), and EVERY question of the paper is removed first, so running it again
    replaces instead of duplicating, and a question whose approval was withdrawn (e.g. its key changed) disappears
    from the index instead of staying searchable."""
    rows = [
        q
        for q in paper.questions
        if include_unreviewed or q.review_status == "approved"
    ]
    try:
        store.delete(ids=[f"exam-{q.id}" for q in paper.questions])
    except Exception:  # noqa: BLE001  (first run: nothing to delete)
        pass
    if not rows:
        log(
            "nothing to index (no approved questions; use approve, or --include-unreviewed to test)"
        )
        return 0

    def _metadata(q: EsslceQuestion) -> dict:
        md = {
            "kind": "esslce_question",
            "paper_id": paper.id,
            "question_id": q.id,
            "subject": paper.subject,
            "stream": paper.stream,
            "exam_kind": paper.exam_kind,
            "year_ec": paper.year_ec,
            "item_no": q.item_no,
            "review_status": q.review_status,
            "has_key": has_key(q),
        }
        unit_info = best_unit(q)  # (grade, unit, verified) or None - omit the keys entirely
        if unit_info is not None:  # omit the keys entirely rather than pass None as a value
            md["grade"], md["unit"], md["unit_verified"] = unit_info
        return md

    store.add_texts(
        texts=[embed_text(paper, q) for q in rows],
        metadatas=[_metadata(q) for q in rows],
        ids=[f"exam-{q.id}" for q in rows],
    )
    log(f"indexed {len(rows)} questions into the exam collection")
    return len(rows)


# ---------------------------------------------------------------------------- units, time, completeness
def set_unit(
    db, paper: EsslcePaper, items, grade: int, unit: str, section: str | None = None
) -> int:
    """A person says which textbook unit these questions belong to. Stored as the rank-0 link, verified; it replaces
    earlier verified links and is used before any search suggestion (and survives `link` being run again)."""
    n = 0
    for q in paper.questions:
        if q.item_no not in items:
            continue
        db.query(EsslceTopicLink).filter(
            EsslceTopicLink.question_id == q.id, EsslceTopicLink.verified.is_(True)
        ).delete()
        db.add(
            EsslceTopicLink(
                question_id=q.id,
                rank=0,
                score=0.0,
                grade=grade,
                unit=unit,
                section=section,
                verified=True,
            )
        )
        n += 1
    db.commit()
    return n


def set_duration(db, paper: EsslcePaper, minutes) -> None:
    paper.duration_minutes = minutes
    db.commit()


def paper_complete(paper: EsslcePaper) -> bool:
    """Every item number from the first to the last expected one is present."""
    have = {q.item_no for q in paper.questions}
    return paper.expected_last is not None and all(
        n in have for n in range(paper.expected_first or 1, paper.expected_last + 1)
    )


def _diagram_photo_path(q: EsslceQuestion) -> str | None:
    paper = q.paper
    page = q.figure_page or q.printed_page
    if not paper or not paper.source_dir or not page:
        return None
    return f"{paper.source_dir}/p{page:02d}.jpg"


def question_page_image(q: EsslceQuestion) -> bytes | None:
    """The real source photo of this question's printed page, for the (rare) item that genuinely needs a
    figure/table/diagram the vision model couldn't transcribe as text. Always the literal page photo
    captured during extraction - NEVER regenerated or redrawn, so nothing here can be a fabricated
    recreation of a real exam figure. None if the paper predates `source_dir` being recorded, or the
    expected file is missing (never guessed, never a broken reference shown to a student). Reads from
    Supabase Storage in production, local disk in dev (storage.download's own fallback) - same relative
    path either way, so no DB schema change was needed for the move. Always fetches fresh (never cached) -
    unlike _diagram_image_exists below, a caller here wants the actual current bytes to display."""
    path = _diagram_photo_path(q)
    if path is None:
        return None
    return storage.download("exam-pages", path)


def eligible(q: EsslceQuestion) -> bool:
    """Can be shown to a student: approved, has a key, and - if it needs a figure - a source page
    photo is at least recorded for it (paper.source_dir and printed_page both set).

    Does NOT verify the photo is actually fetchable right now. Two earlier attempts at that (a
    live Storage call per diagram question on every /subjects and /papers listing request, then
    the same call cached and given a short timeout) were both confirmed live in production to
    make Storage's own slowness/unreachability take down the WHOLE service - with a single
    worker process, one listing request waiting on Storage blocks every other concurrent request
    behind it, and a hung Storage call turned a handful of diagram questions into a multi-minute
    outage for every student. The actual fetch - and its own graceful "no image" fallback -
    already happens at the one place that needs the real bytes: _build_outputs()'s
    question_page_image() call (api/routes_esslce.py), scoped to only the handful of questions
    actually being served in one response, never the whole corpus's diagram questions at once.
    If a specific photo turns out to be missing there, that question's image is just omitted -
    a small, isolated gap, not a reason to risk the entire listing path on a network call again."""
    if q.review_status != "approved" or not has_key(q):
        return False
    if not q.has_diagram:
        return True
    return _diagram_photo_path(q) is not None


def single_key_filter():
    """SQL filter: the question has one correct printed option (no printed_issue). For features that can
    only show a single right answer, such as a Telegram quiz poll."""
    return EsslceQuestion.printed_issue.is_(None)


def eligible_filter():
    """The exact same rule as eligible() above, as a SQLAlchemy filter instead of a per-object
    Python check - for a query that needs to COUNT eligible questions (api/routes_esslce.py's
    /subjects and /papers) without first loading every paper's every question as a Python ORM
    object just to throw almost all of them away. Confirmed live in production: db.query(
    EsslcePaper).all() then `sum(1 for q in paper.questions if eligible(q))` across the whole
    bank (65 papers, 5,050 questions at the time) materialized enough objects to OOM-kill the
    single worker process outright - no exception, no log line, just an instance restart.
    Must be kept in sync with eligible() by hand; requires the query to join EsslcePaper (for
    source_dir) and EsslceQuestion."""
    return and_(
        EsslceQuestion.review_status == "approved",
        or_(EsslceQuestion.answer_index.isnot(None), EsslceQuestion.printed_issue.isnot(None)),
        or_(
            EsslceQuestion.has_diagram.is_(False),
            and_(
                EsslcePaper.source_dir.isnot(None),
                EsslceQuestion.printed_page.isnot(None),
            ),
        ),
    )


def best_unit(q: EsslceQuestion):
    """(grade, unit, verified) for a question, or None. A human-verified link wins; otherwise the closest
    search result. Always None for ESSLCE_SKILL_STRAND_SUBJECTS (English, SAT) - those are organized by
    skill strand (skill_strand(), below), never by textbook chapter, even if the generic embedding-based
    chapter-linker already produced a link for one of their questions (confirmed live: English chapter
    links exist, e.g. "Unit 1: Sustainable Development" - a reading-passage theme, not a grammar point)."""
    if q.paper.subject in ESSLCE_SKILL_STRAND_SUBJECTS:
        return None
    # `rank` follows the review order (by grade, then distance), so the closest match is chosen by SCORE
    links = sorted(
        q.links,
        key=lambda l: (not l.verified, l.score if l.score is not None else 9.0, l.rank),
    )
    if not links or not links[0].unit:
        return None
    return links[0].grade, links[0].unit, bool(links[0].verified)


# ---------------------------------------------------------------------------- statistics
def unit_stats(db, subject: str | None = None) -> list:
    """Deterministic (no LLM) per-(subject, grade, unit) question counts across every loaded paper, using
    best_unit(q) - the same attribution reviewers and index_questions already use - to attribute each question
    to a unit. Surfaces which units are most heavily tested in the NATIONAL exam (pilot and model papers are not
    counted); this is a count, not a ranking decision.

    Queries only the columns best_unit()/this function actually read (each question's topic links, review
    status, subject/year) via a SQL filter and an inner join to EsslceTopicLink, not full EsslceQuestion
    ORM objects - same N+1 full-materialization bug already fixed in eligible_units()/
    eligible_skill_strands()/diagnostic_questions() (this file): the old `for question in paper.questions`
    loop materialized every question (stem/options/explanation/verification_code and all) of every loaded
    paper just to count them, which was enough to OOM-kill the single worker on a large subject. This
    function is now also called by studyplan/planner.py once per plan generation, a second caller that
    would otherwise hit the exact same wall."""
    link_rows = (
        db.query(
            EsslceQuestion.id,
            EsslcePaper.subject,
            EsslcePaper.year_ec,
            EsslceQuestion.review_status,
            EsslceTopicLink.grade,
            EsslceTopicLink.unit,
            EsslceTopicLink.verified,
            EsslceTopicLink.score,
            EsslceTopicLink.rank,
        )
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .join(EsslceTopicLink, EsslceTopicLink.question_id == EsslceQuestion.id)
        # best_unit()'s own subject short-circuit, pulled into the query: English/SAT are organized by
        # skill strand, never by textbook chapter, even though the generic embedding-based chapter-linker
        # has still produced (unused) topic links for some of their questions.
        .filter(~EsslcePaper.subject.in_(ESSLCE_SKILL_STRAND_SUBJECTS), EsslcePaper.exam_kind == "national")
    )
    if subject:
        link_rows = link_rows.filter(EsslcePaper.subject == subject)

    by_question: dict[int, dict] = {}
    for qid, q_subject, year_ec, review_status, grade, unit, verified, score, rank in link_rows.all():
        info = by_question.setdefault(
            qid, {"subject": q_subject, "year_ec": year_ec, "review_status": review_status, "links": []}
        )
        info["links"].append(
            SimpleNamespace(grade=grade, unit=unit, verified=verified, score=score, rank=rank)
        )

    rows: dict = {}
    for info in by_question.values():
        links = sorted(
            info["links"],
            key=lambda l: (not l.verified, l.score if l.score is not None else 9.0, l.rank),
        )
        if not links or not links[0].unit:
            continue
        grade, unit, verified = links[0].grade, links[0].unit, bool(links[0].verified)
        key = (info["subject"], grade, unit)
        row = rows.setdefault(
            key,
            {
                "subject": info["subject"],
                "grade": grade,
                "unit": unit,
                "all_count": 0,
                "approved_count": 0,
                "years": set(),
                "verified": False,
            },
        )
        row["all_count"] += 1
        if info["review_status"] == "approved":
            row["approved_count"] += 1
        row["years"].add(info["year_ec"])
        row["verified"] = row["verified"] or verified
    out = [{**row, "years": sorted(row["years"])} for row in rows.values()]
    out.sort(key=lambda r: r["all_count"], reverse=True)
    return out


# English and the Scholastic Aptitude Test (extract.SUBJECTS_WITH_SECTIONS) aren't organized by textbook
# topic the way every other subject is - a grammar question isn't "about" any one textbook unit, and a bare
# vocabulary/spelling item often has no textbook passage to ground against at all (this is why English's
# solve yield is lower than other subjects: quote_in_passage has nothing to cite for those). The exam's OWN
# printed section headings ("Word Spelling", "Sentence Correction", "Analogy", "Quantitative Reasoning", ...)
# already carry this structure - already captured for free in `part`/`section` during parsing (tools.py's
# @part/@section markup, confirmed against the real loaded English 2018 paper and the real SAT 2018 photos)
# - so this needs no new LLM call and no new column, just a deterministic keyword match against the
# official, recurring EAES section vocabulary (grounded in the real papers, not guessed).
_SKILL_STRAND_KEYWORDS = [
    # Specific labels first - every one below this point is a narrower match that must win over a
    # generic fallback further down (e.g. "letter writing"/"paragraph writing" over bare "writing";
    # "vocabulary" over the bare "incomplete sentence" fill-in-the-blank boilerplate shared by both a
    # grammar and a vocabulary section). skill_strand() returns on the FIRST match, so order is the rule.
    ("spelling", "Spelling"),
    ("punctuation", "Punctuation & Capitalization"),
    ("capitalization", "Punctuation & Capitalization"),
    ("paragraph coherence", "Paragraph Coherence"),
    ("letter writing", "Letter Writing"),
    ("paragraph writing", "Paragraph Writing"),
    ("reading passage", "Reading Comprehension"),
    ("reading comprehension", "Reading Comprehension"),
    ("comprehnsion", "Reading Comprehension"),  # confirmed real typo in a loaded paper's own section heading
    ("classification", "Classification"),
    ("sentence correction", "Sentence Correction"),
    ("analogy", "Analogy"),
    ("antonym", "Antonyms"),
    ("synonym", "Synonyms"),
    ("word substitution", "Word Substitution"),
    ("substitution", "Word Substitution"),  # a paper's own heading sometimes drops "word" ("Substitution (47-57)")
    ("completion", "Sentence Completion"),
    ("sentence comprehension", "Sentence Comprehension"),
    ("complete the dialogue", "Sentence Comprehension"),
    ("communicative activities", "Sentence Comprehension"),  # same dialogue-completion skill, bare section heading
    ("quantitative reasoning", "Quantitative Reasoning"),
    ("use the information given in the table", "Quantitative Reasoning"),  # a table-based item whose own section
    ("based on the data given in the table", "Quantitative Reasoning"),    # heading didn't repeat "Quantitative
    ("based on the table", "Quantitative Reasoning"),                      # Reasoning" (confirmed: SAT items 56-60)
    ("compare quantity", "Quantitative Reasoning"),
    ("vocabulary", "Vocabulary"),
    ("meaning of the underlined", "Vocabulary"),
    ("word order", "Word Order"),
    ("not in the right order", "Word Order"),
    ("language focus", "Grammar"),
    ("writing", "Writing"),  # generic - after letter/paragraph writing above, which are the specific cases
    # Lowest priority: the bare "fill in the blank, choose the word/phrase that completes the sentence"
    # instruction text is reused for BOTH a grammar section and a vocabulary section in the same paper,
    # distinguished only by whether the heading itself said "Vocabulary" - so this only ever fires once
    # every more specific label above it has already failed to match.
    ("incomplete sentence", "Grammar"),
]


def skill_strand(q: EsslceQuestion) -> str | None:
    """A deterministic (no LLM) skill-strand label for a question, for subjects that aren't organized by
    textbook topic - parallel to best_unit(), but along the skill axis (Grammar, Vocabulary, Reading
    Comprehension, ...) rather than the topic axis. A self-contained reading-comprehension item is
    unambiguous (it has a passage); everything else is read off the exam's own section/part headings.
    None when nothing is recognized - never guessed."""
    if q.passage_id is not None:
        return "Reading Comprehension"
    haystack = f"{q.part or ''} {q.section or ''}".lower()
    for needle, label in _SKILL_STRAND_KEYWORDS:
        if needle in haystack:
            return label
    return None


def eligible_skill_strands(db, subject: str, exam_kinds: tuple = EXAM_KINDS) -> list:
    """Skill strands with >=1 eligible question, for a student-facing picker - parallel to eligible_units(),
    along the skill axis instead of the topic axis. exam_kinds: which papers count; the picker uses every kind,
    readiness weights use ("national",) because they stand for the make-up of the national exam.

    Queries only the 3 columns skill_strand() actually reads (passage_id, part, section) via a
    SQL filter (eligible_filter()), not full EsslceQuestion ORM objects - confirmed live in
    production that materializing every question of a subject (passage/stem/options/explanation/
    verification_code and all) just to classify it was enough to OOM-kill the single worker
    process once a subject had hundreds of questions. skill_strand() itself is unchanged and
    doesn't care that it's being handed a lightweight stand-in instead of a real ORM row - it
    only ever reads these same 3 attributes."""
    rows = (
        db.query(EsslceQuestion.passage_id, EsslceQuestion.part, EsslceQuestion.section)
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind.in_(exam_kinds), eligible_filter())
        .all()
    )
    counts: dict = {}
    for passage_id, part, section in rows:
        strand = skill_strand(SimpleNamespace(passage_id=passage_id, part=part, section=section))
        if strand is None:
            continue
        counts[strand] = counts.get(strand, 0) + 1
    return [{"skill": s, "questions": n} for s, n in sorted(counts.items())]


def diagnostic_questions(db, subject: str, exam_kinds: tuple, count: int = 15, stream: str | None = None) -> list:
    """A fixed, one-shot set of questions DELIBERATELY spread across this subject's units/skills, for a
    baseline check - unlike practice.selection.pick_questions (optimized for mastery over an ongoing
    session), this optimizes for topic COVERAGE in a single short test. Round-robins one question per
    topic group (best_unit, falling back to skill_strand, falling back to "uncategorized") in stable
    sorted order, cycling until `count` is reached or every eligible question has been used. Never
    excludes previously-attempted questions - this is a rough baseline, not a bias-controlled instrument,
    and over-engineering that guarantee isn't worth it for a once-in-a-while check.

    The grouping pass below only ever needs a question's id plus the handful of fields best_unit()/
    skill_strand() read (topic links, passage_id, part, section) - not full EsslceQuestion ORM
    objects (stem/options/explanation/verification_code and all), same reason as eligible_units()/
    eligible_skill_strands() above. Only the final `count`-sized selection is fetched as real rows,
    since that's the only part that actually needs to be rendered to a student. exam_kinds: which papers count (one
    section of the app serves one kind)."""
    light_q = (
        db.query(
            EsslceQuestion.id,
            EsslceQuestion.passage_id,
            EsslceQuestion.part,
            EsslceQuestion.section,
        )
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind.in_(exam_kinds), eligible_filter())
    )
    if stream:
        light_q = light_q.filter(EsslcePaper.stream == stream)
    light_rows = light_q.order_by(EsslceQuestion.id).all()
    if not light_rows:
        return []

    links_by_qid: dict[int, list] = {}
    if subject not in ESSLCE_SKILL_STRAND_SUBJECTS:
        qids = [r.id for r in light_rows]
        for qid, grade, unit, verified, score, rank in (
            db.query(
                EsslceTopicLink.question_id,
                EsslceTopicLink.grade,
                EsslceTopicLink.unit,
                EsslceTopicLink.verified,
                EsslceTopicLink.score,
                EsslceTopicLink.rank,
            )
            .filter(EsslceTopicLink.question_id.in_(qids))
            .all()
        ):
            links_by_qid.setdefault(qid, []).append(
                SimpleNamespace(grade=grade, unit=unit, verified=verified, score=score, rank=rank)
            )

    groups: dict = {}
    for r in light_rows:
        unit_info = None
        links = links_by_qid.get(r.id)
        if links:
            links.sort(key=lambda l: (not l.verified, l.score if l.score is not None else 9.0, l.rank))
            if links[0].unit:
                unit_info = (links[0].grade, links[0].unit)
        key = f"unit:{unit_info[0]}:{unit_info[1]}" if unit_info else None
        if key is None:
            strand = skill_strand(SimpleNamespace(passage_id=r.passage_id, part=r.part, section=r.section))
            key = f"skill:{strand}" if strand else "uncategorized"
        groups.setdefault(key, []).append(r.id)

    picked_ids: list = []
    group_keys = sorted(groups)
    cursors = {k: 0 for k in group_keys}
    while len(picked_ids) < count and any(cursors[k] < len(groups[k]) for k in group_keys):
        for k in group_keys:
            if cursors[k] < len(groups[k]):
                picked_ids.append(groups[k][cursors[k]])
                cursors[k] += 1
                if len(picked_ids) >= count:
                    break

    by_id = {q.id: q for q in db.query(EsslceQuestion).filter(EsslceQuestion.id.in_(picked_ids)).all()}
    return [by_id[i] for i in picked_ids if i in by_id]


def eligible_units(db, subject: str, exam_kinds: tuple = EXAM_KINDS) -> list:
    """Units with >=1 eligible (approved, keyed, no-diagram) question, for a student-facing unit picker -
    unlike unit_stats (admin-facing, counts every loaded question regardless of review state), this only
    ever surfaces what a student could actually be served right now. exam_kinds: which papers count; the picker
    and practice use every kind, readiness weights use ("national",) (see eligible_skill_strands).

    Queries only the columns best_unit() actually reads (each question's topic links: grade,
    unit, verified, score, rank) via a SQL filter (eligible_filter()) and an inner join to
    EsslceTopicLink, not full EsslceQuestion ORM objects - same reason as eligible_skill_strands()
    above: materializing every question of a subject (hundreds, for biology/chemistry) was enough
    to OOM-kill the single worker process. best_unit()'s own subject short-circuit is pulled up
    front here instead, since this function already knows the subject before querying at all."""
    if subject in ESSLCE_SKILL_STRAND_SUBJECTS:
        return []
    rows = (
        db.query(
            EsslceQuestion.id,
            EsslceTopicLink.grade,
            EsslceTopicLink.unit,
            EsslceTopicLink.verified,
            EsslceTopicLink.score,
            EsslceTopicLink.rank,
        )
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .join(EsslceTopicLink, EsslceTopicLink.question_id == EsslceQuestion.id)
        .filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind.in_(exam_kinds), eligible_filter())
        .all()
    )
    by_question: dict[int, list] = {}
    for qid, grade, unit, verified, score, rank in rows:
        by_question.setdefault(qid, []).append(
            SimpleNamespace(grade=grade, unit=unit, verified=verified, score=score, rank=rank)
        )
    counts: dict = {}
    for links in by_question.values():
        links.sort(key=lambda l: (not l.verified, l.score if l.score is not None else 9.0, l.rank))
        if not links[0].unit:
            continue
        key = (links[0].grade, links[0].unit)
        counts[key] = counts.get(key, 0) + 1
    return [
        {"grade": grade, "unit": unit, "questions": n}
        for (grade, unit), n in sorted(counts.items())
    ]


# ---------------------------------------------------------------------------- mass challenge (daily group practice)
# Deliberately just the ESSLCE-relevant, unit-organized subjects - the same set subject_visible()
# partitions by stream (config/constants.py). English/SAT are organized by skill strand, not unit
# (eligible_units() already returns [] for them - see ESSLCE_SKILL_STRAND_SUBJECTS below), so they
# naturally never come up in this rotation; that's consistent with the feature being explicitly
# unit-based, not a gap. Sorted for a stable, deterministic rotation order.
MASS_CHALLENGE_SUBJECTS = sorted(STREAM_PARTITIONED_SUBJECTS)


UNIT_PICK_RECENT_DAYS = 14  # a unit used for the subject's mass practice this recently is skipped
UNIT_PICK_ACCURACY_DAYS = 60  # how far back the group's answers count toward a unit's difficulty


def rank_units(units: list[dict], accuracy: dict, recent: set) -> list[dict]:
    """Orders candidate units for a day's mass practice, best first. units: eligible_units() rows
    ({grade, unit, questions}); accuracy: {(grade, unit): (correct, attempted)} from every student's
    recent answers; recent: {(grade, unit)} used lately for this subject.

    A unit's score is how often past exams test it (its share of the subject's past questions)
    times how hard students find it. Difficulty is 1 - (correct + 1) / (attempted + 2): an unpractised
    unit starts at 0.5, and a handful of answers can only move it part of the way, so a unit is not
    labelled easy or hard from two answers. Units used recently go last, so the rotation still moves
    through the subject when every unit is recent. Ties break on the unit name, so the same inputs
    always give the same pick."""
    total = sum(u["questions"] for u in units) or 1

    def score(u):
        correct, attempted = accuracy.get((u["grade"], u["unit"]), (0, 0))
        difficulty = 1 - (correct + 1) / (attempted + 2)
        return (u["questions"] / total) * difficulty

    return sorted(units, key=lambda u: ((u["grade"], u["unit"]) in recent, -score(u), u["unit"]))


def _group_unit_accuracy(db, subject: str) -> dict:
    """{(grade, unit): (correct, attempted)} over every student's answers in the last
    UNIT_PICK_ACCURACY_DAYS days, each question assigned to its best unit."""
    since = datetime.utcnow() - timedelta(days=UNIT_PICK_ACCURACY_DAYS)
    answers = (
        db.query(EsslceAttempt.question_id, EsslceAttempt.is_correct)
        .join(EsslcePaper, EsslceAttempt.paper_id == EsslcePaper.id)
        .filter(EsslcePaper.subject == subject, EsslceAttempt.created_at >= since)
        .all()
    )
    if not answers:
        return {}
    links = (
        db.query(
            EsslceTopicLink.question_id,
            EsslceTopicLink.grade,
            EsslceTopicLink.unit,
            EsslceTopicLink.verified,
            EsslceTopicLink.score,
            EsslceTopicLink.rank,
        )
        .filter(EsslceTopicLink.question_id.in_({qid for qid, _ in answers}))
        .all()
    )
    by_question: dict = {}
    for qid, grade, unit, verified, sc, rank in links:
        by_question.setdefault(qid, []).append(SimpleNamespace(grade=grade, unit=unit, verified=verified, score=sc, rank=rank))
    best = {}
    for qid, ls in by_question.items():
        ls.sort(key=lambda l: (not l.verified, l.score if l.score is not None else 9.0, l.rank))
        if ls[0].unit:
            best[qid] = (ls[0].grade, ls[0].unit)
    out: dict = {}
    for qid, ok in answers:
        key = best.get(qid)
        if key is None:
            continue
        correct, attempted = out.get(key, (0, 0))
        out[key] = (correct + int(ok), attempted + 1)
    return out


def _recent_units(db, subject: str, today) -> set:
    from exams.models import MassChallenge

    since = today - timedelta(days=UNIT_PICK_RECENT_DAYS)
    return {
        (grade, unit)
        for grade, unit in db.query(MassChallenge.grade, MassChallenge.unit).filter(
            MassChallenge.subject == subject, MassChallenge.date >= since, MassChallenge.date < today
        )
    }


def _pick_unit_from(db, subjects: list[str], today) -> tuple[str, int | None, str] | None:
    """The subject rotates by day of year over `subjects`, skipping any subject with no eligible
    units, so every subject keeps getting its turn. Within the day's subject the unit is
    rank_units()'s first choice: tested often, found hard, not used in the last two weeks.
    Returns None only if nothing in `subjects` is eligible at all."""
    day_index = today.timetuple().tm_yday
    n = len(subjects)
    for offset in range(n):
        subject = subjects[(day_index + offset) % n]
        units = eligible_units(db, subject)
        if units:
            best = rank_units(units, _group_unit_accuracy(db, subject), _recent_units(db, subject, today))[0]
            return subject, best["grade"], best["unit"]
    return None


def pick_todays_unit(db, today) -> tuple[str, int | None, str] | None:
    """The single combined rotation across every stream-partitioned subject - see
    pick_todays_challenges below for the stream-aware version actually used to build a day's
    MassChallenge row(s); this stays a thin wrapper since it's also the simplest thing to point a
    direct test at."""
    return _pick_unit_from(db, MASS_CHALLENGE_SUBJECTS, today)


def pick_todays_challenges(db, today) -> list[dict]:
    """One day's mass-challenge events: a list of 1 or 2 dicts, each {stream, subject, grade, unit}.

    The day's subject is chosen by the single combined rotation above (pick_todays_unit). If that
    subject is common to both streams (English/SAT/Math), there's exactly one event, stream="".
    Otherwise that subject only serves ONE stream (e.g. chemistry is natural-only) - the OTHER
    stream would get nothing at all that day, so a second event is picked independently, rotating
    over just that other stream's own subject list the same way (same day_index, so it's equally
    deterministic and reproducible, just over a different, smaller list). Returns an empty list
    only if literally nothing in the whole bank is eligible yet."""
    day_index = today.timetuple().tm_yday
    main = _pick_unit_from(db, MASS_CHALLENGE_SUBJECTS, today)
    if main is None:
        return []
    subject, grade, unit = main
    if subject in COMMON_SUBJECTS:
        return [{"stream": "", "subject": subject, "grade": grade, "unit": unit}]

    primary_stream = "natural_science" if subject in NATURAL_ONLY_SUBJECTS else "social_science"
    challenges = [{"stream": primary_stream, "subject": subject, "grade": grade, "unit": unit}]

    other_stream = "social_science" if primary_stream == "natural_science" else "natural_science"
    other_subjects = sorted(SOCIAL_ONLY_SUBJECTS if other_stream == "social_science" else NATURAL_ONLY_SUBJECTS)
    other = _pick_unit_from(db, other_subjects, today)
    if other:
        o_subject, o_grade, o_unit = other
        challenges.append({"stream": other_stream, "subject": o_subject, "grade": o_grade, "unit": o_unit})
    return challenges


def pick_mass_challenge_questions(
    db, subject: str, grade: int | None, unit: str, count: int
) -> list[int]:
    """unit_question_ids sampled down to `count` question ids, leaving out faulty printed questions: a mass
    challenge question is answered as a Telegram quiz poll, which marks exactly one option correct."""
    unit_ids = unit_question_ids(db, subject, grade, unit)
    matching_ids = [
        qid for (qid,) in db.query(EsslceQuestion.id)
        .filter(EsslceQuestion.id.in_(unit_ids), single_key_filter())
        .order_by(EsslceQuestion.id)
    ]
    return random.sample(matching_ids, min(count, len(matching_ids)))


def unit_question_ids(db, subject: str, grade: int | None, unit: str) -> list[int]:
    """Every eligible question whose best textbook link is this (grade, unit), sorted by id - the
    same unit-filtered pool /esslce/next's own `unit` request param builds (same query shape as
    eligible_units() above, narrowed to one unit). Not per-request: the mass challenge uses it once
    a day and the unit insight once per unit, so the simpler column query is enough."""
    rows = (
        db.query(
            EsslceQuestion.id,
            EsslceTopicLink.grade,
            EsslceTopicLink.unit,
            EsslceTopicLink.verified,
            EsslceTopicLink.score,
            EsslceTopicLink.rank,
        )
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .join(EsslceTopicLink, EsslceTopicLink.question_id == EsslceQuestion.id)
        .filter(EsslcePaper.subject == subject, eligible_filter())
        .all()
    )
    by_question: dict[int, list] = {}
    for qid, g, u, verified, score, rank in rows:
        by_question.setdefault(qid, []).append(
            SimpleNamespace(grade=g, unit=u, verified=verified, score=score, rank=rank)
        )
    matching_ids = []
    for qid, links in by_question.items():
        links.sort(key=lambda l: (not l.verified, l.score if l.score is not None else 9.0, l.rank))
        if links[0].unit == unit and (grade is None or links[0].grade == grade):
            matching_ids.append(qid)
    matching_ids.sort()
    return matching_ids


UNIT_INSIGHT_MIN_QUESTIONS = 3  # fewer past questions than this isn't a pattern worth summarising
UNIT_INSIGHT_SAMPLE = 15  # past questions shown to the model; the counts always use all of them

UNIT_INSIGHT_PROMPT = """Below are real questions from past Ethiopian Grade 12 national exams (ESSLCE) in \
{subject}, all from the textbook unit "{unit}", each with its correct answer.

{questions}

Using ONLY these questions, describe how this unit is tested. Do not add topics that are not in the \
questions above. Write plain text with no LaTeX, no markdown and no symbols like $ or \\.
Reply with only a JSON object:
{{"concepts": ["3 to 5 concepts or facts that come up again and again"],
  "styles": ["2 or 3 ways questions are asked, e.g. calculate a value, pick the correct statement, interpret a graph"],
  "tips": ["2 or 3 short, concrete tips for answering these questions correctly"]}}"""


def unit_exam_stats(db, subject: str, grade: int | None, unit: str) -> dict:
    """How often a unit appears in past NATIONAL papers, counted from the exam bank itself: question ids,
    years (E.C.) it appeared in, questions per year, and how many distinct national years the subject has.
    Pilot and model papers are left out: they would inflate "appeared in N of M years"."""
    ids = [
        qid for (qid,) in db.query(EsslceQuestion.id)
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslceQuestion.id.in_(unit_question_ids(db, subject, grade, unit)), EsslcePaper.exam_kind == "national")
    ]
    per_year: dict = {}
    if ids:
        for year in (
            db.query(EsslcePaper.year_ec)
            .join(EsslceQuestion, EsslceQuestion.paper_id == EsslcePaper.id)
            .filter(EsslceQuestion.id.in_(ids))
        ):
            per_year[year[0]] = per_year.get(year[0], 0) + 1
    total_years = (
        db.query(EsslcePaper.year_ec)
        .filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind == "national")
        .distinct()
        .count()
    )
    return {
        "question_ids": ids,
        "per_year": dict(sorted(per_year.items())),
        "years_appeared": len(per_year),
        "total_years": total_years,
    }


def get_or_create_unit_insight(db, llm, subject: str, grade: int | None, unit: str):
    """Cached per unit (UnitInsight), generated on first request. Returns None when the unit has
    too few past questions to show a pattern, or the model's reply can't be used."""
    from exams.models import UnitInsight

    row = (
        db.query(UnitInsight)
        .filter(UnitInsight.subject == subject, UnitInsight.grade == grade, UnitInsight.unit == unit)
        .one_or_none()
    )
    if row is not None:
        return row

    stats = unit_exam_stats(db, subject, grade, unit)
    if len(stats["question_ids"]) < UNIT_INSIGHT_MIN_QUESTIONS:
        return None
    sample = random.Random(0).sample(stats["question_ids"], min(UNIT_INSIGHT_SAMPLE, len(stats["question_ids"])))
    questions = db.query(EsslceQuestion).filter(EsslceQuestion.id.in_(sample)).all()
    listing = "\n\n".join(
        f"Q{i + 1}. {q.stem}\n"
        + "\n".join(f"  {L}) {opt}" for L, opt in zip("ABCD", q.options or []))
        + f"\n  Answer: {key_text(q)}"
        for i, q in enumerate(questions)
    )
    raw = llm.chat(
        messages=[{"role": "user", "content": UNIT_INSIGHT_PROMPT.format(subject=subject, unit=unit, questions=listing)}]
    )["choices"][0]["message"]["content"] or ""
    data = parse_json_object(raw)
    if not data or not all(isinstance(data.get(k), list) and data[k] for k in ("concepts", "styles", "tips")):
        return None
    row = UnitInsight(
        subject=subject,
        grade=grade,
        unit=unit,
        concepts=[str(x) for x in data["concepts"]][:5],
        styles=[str(x) for x in data["styles"]][:3],
        tips=[str(x) for x in data["tips"]][:3],
    )
    db.add(row)
    db.commit()
    return row


# ---------------------------------------------------------------------------- student progress + recommendation
# Fewer attempts than this isn't a real signal that a topic is weak - it's noise from one lucky or unlucky
# guess (GPT's own review of this project put it well: "do not label a topic mastered based on one correct
# answer" - the same caution applies in the other direction, to calling something weak).
MIN_ATTEMPTS_FOR_SIGNAL = 3

READINESS_MIN_ANSWERS = 10  # fewer answers in a subject than this and no projection is shown
GUESS_RATE = 0.25  # four options: what a student scores knowing nothing


def readiness(progress: dict, exam_weights: list[dict], axis: str) -> dict:
    """A projected exam score for one subject. progress: student_progress(); exam_weights: the
    subject's eligible units (or skill strands for English/SAT) with their past-question counts,
    which say how much of a real exam each one makes up; axis: "units" or "skills".

    Each unit's expected accuracy is the student's own accuracy in it, pulled toward their overall
    accuracy in the subject by two imaginary answers - so a unit answered twice is not taken at
    face value - and a unit never practised counts at that overall accuracy. The projection is the
    exam-weighted sum. coverage is the share of the exam made up of units with at least
    MIN_ATTEMPTS_FOR_SIGNAL answers: how much of the projection rests on direct evidence."""
    answered = progress["attempted"]
    if answered < READINESS_MIN_ANSWERS:
        return {"projected": None, "coverage": 0.0, "answered": answered}
    overall = (progress["correct"] + 2 * GUESS_RATE) / (answered + 2)
    key = (lambda r: (r["grade"], r["unit"])) if axis == "units" else (lambda r: r["skill"])
    own = {key(r): r for r in progress[axis]}
    total = sum(w["questions"] for w in exam_weights)
    if not total:
        return {"projected": None, "coverage": 0.0, "answered": answered}
    projected = covered = 0.0
    for w in exam_weights:
        share = w["questions"] / total
        r = own.get(key(w))
        if r is None:
            projected += share * overall
            continue
        projected += share * (r["correct"] + 2 * overall) / (r["attempted"] + 2)
        if r["attempted"] >= MIN_ATTEMPTS_FOR_SIGNAL:
            covered += share
    return {"projected": projected, "coverage": covered, "answered": answered}


def student_progress(db, user_id, subject: str, exam_kinds: tuple) -> dict:
    """Per-unit and per-skill-strand accuracy for one student in one subject, from their own attempt
    history. The LATEST attempt per question wins (same ordered-by-timestamp pattern as /next's practice
    pool and /exam-summary), so retrying a question updates its contribution instead of double-counting
    both tries. Units and skills are two independent breakdowns of the SAME attempts (a Reading
    Comprehension item has both a unit via best_unit() and a skill via skill_strand()) - a student can see
    either axis, whichever the subject actually has. exam_kinds: which papers' attempts count - one kind for a
    section's own progress page, every kind for readiness and the study plan (what the student knows)."""
    paper_ids = [
        p.id
        for p in db.query(EsslcePaper.id)
        .filter(EsslcePaper.subject == subject, EsslcePaper.exam_kind.in_(exam_kinds))
        .all()
    ]
    empty = {"units": [], "skills": [], "attempted": 0, "correct": 0}
    if not paper_ids:
        return empty

    latest: dict[int, bool] = {}
    for qid, ok, _ts in (
        db.query(EsslceAttempt.question_id, EsslceAttempt.is_correct, EsslceAttempt.created_at)
        .filter(EsslceAttempt.user_id == user_id, EsslceAttempt.paper_id.in_(paper_ids))
        .order_by(EsslceAttempt.created_at)
    ):
        latest[qid] = ok  # ordered by time, so the latest attempt wins
    if not latest:
        return empty

    # best_unit(q) below reads q.paper.subject and q.links for every question - without eager loading,
    # each of those is a SEPARATE lazy-loaded query per question (both relationships default to
    # lazy="select"), so this call alone turns into 2 extra round trips PER ATTEMPTED QUESTION. Confirmed
    # live: a student with ~30 attempts took 16 SECONDS on this endpoint before this fix, on a connection
    # with ~500ms round-trip latency - the same N+1 pattern already fixed elsewhere in this file
    # (eligible_units, eligible_skill_strands, diagnostic_questions, unit_stats), just missed here since
    # this function's own query is already bounded by attempt count, not full subject size, so it never
    # showed up as an outright OOM the way those did.
    questions = {
        q.id: q
        for q in db.query(EsslceQuestion)
        .options(joinedload(EsslceQuestion.paper), selectinload(EsslceQuestion.links))
        .filter(EsslceQuestion.id.in_(latest.keys()))
        .all()
    }

    unit_rows: dict = {}
    skill_rows: dict = {}
    for qid, ok in latest.items():
        q = questions.get(qid)
        if q is None:
            continue
        unit_info = best_unit(q)
        if unit_info is not None:
            grade, unit, _verified = unit_info
            row = unit_rows.setdefault(
                (grade, unit), {"grade": grade, "unit": unit, "attempted": 0, "correct": 0}
            )
            row["attempted"] += 1
            row["correct"] += int(ok)
        strand = skill_strand(q)
        if strand is not None:
            row = skill_rows.setdefault(strand, {"skill": strand, "attempted": 0, "correct": 0})
            row["attempted"] += 1
            row["correct"] += int(ok)

    for row in list(unit_rows.values()) + list(skill_rows.values()):
        row["accuracy"] = row["correct"] / row["attempted"]

    return {
        "units": sorted(unit_rows.values(), key=lambda r: (r["accuracy"], -r["attempted"])),
        "skills": sorted(skill_rows.values(), key=lambda r: (r["accuracy"], -r["attempted"])),
        "attempted": len(latest),
        "correct": sum(latest.values()),
    }


REVIEW_INTERVALS_DAYS = (1, 3, 7)


def review_due(history: list, now: datetime) -> bool:
    """Spaced review of one question for one student. `history` is that student's attempts at it,
    oldest first, as (is_correct, created_at). A question enters review when answered wrong and
    comes back after 1, 3, then 7 days: the gap is chosen by how many correct answers in a row
    have followed the most recent wrong one. Three in a row and it leaves review; a wrong answer at
    any point starts the 1-3-7 cycle again."""
    last_wrong = max((i for i, (ok, _ts) in enumerate(history) if not ok), default=None)
    if last_wrong is None:
        return False
    streak = len(history) - 1 - last_wrong
    if streak >= len(REVIEW_INTERVALS_DAYS):
        return False
    return now >= history[-1][1] + timedelta(days=REVIEW_INTERVALS_DAYS[streak])


def review_due_ids(db, user_id) -> dict:
    """{question_id: (exam_kind, subject)} for every question due for spaced review right now, among questions
    still eligible to serve. The exam kind lets each caller keep the review inside one section."""
    query = (
        db.query(EsslceAttempt.question_id, EsslceAttempt.is_correct, EsslceAttempt.created_at)
        .filter(EsslceAttempt.user_id == user_id)
        .order_by(EsslceAttempt.created_at)
    )
    history: dict = {}
    for qid, ok, ts in query:
        history.setdefault(qid, []).append((ok, ts))
    now = datetime.utcnow()
    due = [qid for qid, h in history.items() if review_due(h, now)]
    if not due:
        return {}
    rows = (
        db.query(EsslceQuestion.id, EsslcePaper.exam_kind, EsslcePaper.subject)
        .join(EsslcePaper, EsslceQuestion.paper_id == EsslcePaper.id)
        .filter(EsslceQuestion.id.in_(due), eligible_filter())
    )
    return {qid: (kind, subject) for qid, kind, subject in rows.all()}


def recommend_focus(progress: dict) -> dict | None:
    """The single lowest-accuracy unit or skill with enough attempts to be a real signal - None when
    nothing has reached MIN_ATTEMPTS_FOR_SIGNAL yet, rather than guessing from too little data."""
    candidates = [
        {**r, "kind": "unit", "skill": None}
        for r in progress["units"]
        if r["attempted"] >= MIN_ATTEMPTS_FOR_SIGNAL
    ] + [
        {**r, "kind": "skill", "grade": None, "unit": None}
        for r in progress["skills"]
        if r["attempted"] >= MIN_ATTEMPTS_FOR_SIGNAL
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda r: r["accuracy"])


# ---------------------------------------------------------------------------- status
def status_rows(db) -> list:
    out = []
    for p in (
        db.query(EsslcePaper).order_by(EsslcePaper.subject, EsslcePaper.exam_kind, EsslcePaper.year_ec).all()
    ):
        qs = p.questions
        counts = {}
        for q in qs:
            counts[q.review_status] = counts.get(q.review_status, 0) + 1
        out.append(
            {
                "paper": p.title,
                "questions": len(qs),
                "complete": paper_complete(p),
                "flagged": sum(1 for q in qs if q.flags),
                "keyed": sum(1 for q in qs if has_key(q)),
                "ready_for_students": sum(1 for q in qs if eligible(q)),
                "links": sum(len(q.links) for q in qs),
                "minutes": p.duration_minutes,
                "by_status": counts,
            }
        )
    return out

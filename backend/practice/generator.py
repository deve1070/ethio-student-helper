"""
Generate exam-style multiple-choice questions from a textbook passage, keeping
only the ones that survive every check. The language model is passed in
(`llm.chat(messages=[...])`), so this is testable with a fake.

Flow for one passage:
  1. GENERATE   ask for n questions as JSON, each with a supporting quote
  2. VALIDATE   schema + quote-in-passage + banned patterns + duplicates
  3. BLIND SOLVE a second call (a different model) answers each question from the
                 passage ALONE, without seeing the key, the quote or the
                 explanation, writing its reasoning before its answer; if it
                 picks a different option (or says the passage can't answer),
                 the question is wrong or ambiguous and is dropped. A kept
                 question carries that reasoning as "check_reasoning", so a
                 person reviewing a run can read why the checker agreed
  4. SHUFFLE    options are shuffled deterministically
"""

import json
import logging
from collections import Counter

from practice.validate import (
    VALID_DIFFICULTY,
    check_question,
    content_hash,
    dup_key,
    is_duplicate,
    normalize,
    repair_explanation,
    repair_stem,
    shuffle_options,
    snap_quote,
)

logger = logging.getLogger(__name__)

GENERATE_PROMPT = """You write multiple-choice practice questions for school students preparing for exams.
Use ONLY the passage below. Do not use outside knowledge.

Write {n} questions. Rules:
- Each question has exactly 4 options and exactly ONE correct option.
- Wrong options must be plausible (typical misunderstandings), not silly, and similar in length to the right one.
- Each question must make sense on its own, as if it were printed in a national exam with no reading beside it.
  NEVER use the words passage, text, excerpt, paragraph, context, reading, "above" or "provided" in the question, the options or the explanation.
  BAD: "According to the passage, what is chemistry?"   GOOD: "What is chemistry?"
  Do not write "which of the following is NOT mentioned" questions: they cannot be answered without the reading.
- Do not use "all of the above", "none of the above" or "both A and B".
- Ask about definitions, relationships, causes, comparisons and reasoning that the passage states or directly supports. Do NOT ask for calculations.
- Mix difficulty: "easy" = recall a stated fact, "medium" = understand or compare, "hard" = apply or infer (must still follow from the passage).
- "supporting_quote" must be copied character for character from the passage (6 to 40 words): do not shorten, reword or correct it. It must prove the correct option.
- "explanation" is a worked reasoning of 3 to 5 sentences that a student can learn from:
  first state the fact or rule from the textbook, then show step by step how it leads to the correct option,
  then say why the most tempting wrong option is not right. Plain sentences, no bullet points.
  The options will be shuffled, so NEVER refer to an option by letter, number or position ("option A", "the first option"):
  name it by what it says. Call the source "the textbook", never "the passage" or "the text".

Reply with a JSON array only, no other text. Each item:
{{"question": "...", "options": ["...", "...", "...", "..."], "answer_index": 0, "explanation": "...", "supporting_quote": "...", "difficulty": "easy"}}

PASSAGE:
{passage}
"""

SOLVE_PROMPT = """Answer each multiple-choice question using ONLY the passage below.
For each question, first reason in 1 to 3 sentences from what the passage says, then give the number
(0-3) of the correct option. If the passage does not contain enough information to answer a question
with certainty, give -1 for it.
Reply with a JSON array only, one object per question, in order:
[{{"reasoning": "...", "answer": 2}}]

PASSAGE:
{passage}

QUESTIONS:
{questions}
"""


def _ask(llm, prompt: str) -> str:
    response = llm.chat(messages=[{"role": "user", "content": prompt}])
    return (response["choices"][0]["message"]["content"] or "").strip()


def parse_json_array(raw: str):
    start, end = raw.find("["), raw.rfind("]")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, list) else None


def blind_solve(llm, passage: str, questions: list[dict]) -> list[tuple[int, str] | None]:
    """(answer, reasoning) chosen by a second call that sees no keys, per question.
    None = unusable reply for that question."""
    listing = "\n\n".join(
        f"{i + 1}. {q['question']}\n"
        + "\n".join(f"   {j}) {o}" for j, o in enumerate(q["options"]))
        for i, q in enumerate(questions)
    )
    data = parse_json_array(
        _ask(llm, SOLVE_PROMPT.format(passage=passage, questions=listing))
    )
    if data is None or len(data) != len(questions):
        return [None] * len(questions)
    out = []
    for item in data:
        answer = item.get("answer") if isinstance(item, dict) else None
        reasoning = item.get("reasoning") if isinstance(item, dict) else None
        valid = isinstance(answer, int) and not isinstance(answer, bool) and -1 <= answer <= 3
        out.append((answer, reasoning.strip() if isinstance(reasoning, str) else "") if valid else None)
    return out


class Rejections:
    """Counts why questions were dropped and, if given a list, records each one as {"reason", "question"} so a
    person can read what is being thrown away."""

    def __init__(self, log: list | None = None):
        self.counts: Counter = Counter()
        self.log = log

    def __call__(self, reason: str, q=None):
        self.counts[reason] += 1
        if self.log is not None:
            self.log.append({"reason": reason, "question": q.get("question") if isinstance(q, dict) else None})


def screen_candidates(raw: list, passage: str, n: int, existing, reject: Rejections) -> list[dict]:
    """Step 2 (VALIDATE) on the written questions: repair "according to the passage" and a reworded quote, then keep
    only well-formed questions whose quote is in the passage and that are not duplicates. Used for questions from a
    model (generate_for_passage) and from agents (scripts/agent_questions.py), so both pass the same checks."""
    seen = list(existing)
    candidates = []
    for q in raw[: n + 2]:
        if isinstance(q, dict):
            q["question"] = repair_stem(q.get("question"))  # drop a leading/trailing "according to the passage"
            q["explanation"] = repair_explanation(q.get("explanation"))
            quote = q.get("supporting_quote")
            if isinstance(quote, str) and len(quote.split()) >= 4 and normalize(quote) not in normalize(passage):
                snapped = snap_quote(quote, passage)  # a reworded quote -> the words as printed in the book
                if snapped:
                    q["supporting_quote"] = snapped
        problems = check_question(q, passage)
        if problems:
            reject(problems[0], q)
            continue
        if is_duplicate(q["question"], q["options"][q["answer_index"]], seen):
            reject("duplicate of an existing question", q)
            continue
        seen.append(dup_key(q["question"], q["options"], q["answer_index"]))
        candidates.append(q)
    return candidates


def accept_solved(candidates: list[dict], answers: list, reject: Rejections) -> list[dict]:
    """Steps 3-4 once the blind solver has answered: keep a question only when the solver, which saw no key, picked
    the keyed option; then shuffle its options. answers[i] is (answer, reasoning), or None for an unusable reply."""
    accepted = []
    for q, solved in zip(candidates, answers):
        solver_answer, check_reasoning = solved if solved is not None else (None, "")
        if solver_answer is None:
            reject("blind solver reply unusable", q)
        elif solver_answer == -1:
            reject("blind solver: passage cannot answer it", q)
        elif solver_answer != q["answer_index"]:
            reject("blind solver disagrees with the answer key", q)
        else:
            h = content_hash(q["question"], q["options"])
            options, idx = shuffle_options(q["options"], q["answer_index"], h)
            accepted.append(
                {
                    "question": q["question"].strip(),
                    "options": [o.strip() for o in options],
                    "answer_index": idx,
                    "explanation": q["explanation"].strip(),
                    "supporting_quote": q["supporting_quote"].strip(),
                    "difficulty": q.get("difficulty") if q.get("difficulty") in VALID_DIFFICULTY else "medium",
                    "content_hash": h,
                    "check_reasoning": check_reasoning,
                }
            )
    return accepted


def generate_for_passage(
    gen_llm,
    solve_llm,
    passage: str,
    n: int = 3,
    existing=(),
    rejected_log: list | None = None,
):
    """existing: dup_key(...) tuples of questions we already have.
    rejected_log: if given, every rejected question is appended as {"reason", "question"}
    so you can read what is being thrown away.
    Returns (accepted_questions, Counter of rejection reasons)."""
    reject = Rejections(rejected_log)
    raw = parse_json_array(_ask(gen_llm, GENERATE_PROMPT.format(n=n, passage=passage)))
    if raw is None:
        reject("generator reply was not a JSON array")
        return [], reject.counts
    candidates = screen_candidates(raw, passage, n, existing, reject)
    if not candidates:
        return [], reject.counts
    accepted = accept_solved(candidates, blind_solve(solve_llm, passage, candidates), reject)
    return accepted, reject.counts

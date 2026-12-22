"""
Generate exam-style multiple-choice questions from a textbook passage, keeping
only the ones that survive every check. The language model is passed in
(`llm.chat(messages=[...])`), so this is testable with a fake.

Flow for one passage:
  1. GENERATE   ask for n questions as JSON, each with a supporting quote
  2. VALIDATE   schema + quote-in-passage + banned patterns + duplicates; a problem question's
                 verification code is run and must compute the keyed option and no other
  3. BLIND SOLVE a second call (a different model) answers each question from the
                 passage ALONE (solving a problem itself), without seeing the key, the
                 quote, the explanation or the code, writing its working before its
                 answer and labelling the question's level; if it
                 picks a different option (or says the passage can't answer),
                 the question is wrong or ambiguous and is dropped. A kept
                 question carries that working as "check_working", so a
                 person reviewing a run can read why the checker agreed
  4. SHUFFLE    options are shuffled deterministically
"""

import json
import logging
from collections import Counter

from practice.validate import (
    LEVEL_DIFFICULTY,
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
from utils.calc_check import matching_options, run_verification_code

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
- Ask about definitions, relationships, causes, comparisons and reasoning that the passage states or directly supports. Do NOT ask for calculations: they are written separately, as problem questions.
- Mix difficulty: "easy" = recall a stated fact, "medium" = understand or compare, "hard" = apply or infer (must still follow from the passage).
- "supporting_quote" must be copied character for character from the passage (6 to 40 words): do not shorten, reword or correct it. It must prove the correct option.
- "explanation" is a worked reasoning of 3 to 5 sentences that a student can learn from:
  first state the fact or rule from the textbook, then show step by step how it leads to the correct option,
  then say why the most tempting wrong option is not right. Plain sentences, no bullet points.
  The options will be shuffled, so NEVER refer to an option by letter, number or position ("option A", "the first option"):
  name it by what it says. Call the source "the textbook", never "the passage" or "the text".

Reply with a JSON array only, no other text. Each item:
{{"kind": "concept", "question": "...", "options": ["...", "...", "...", "..."], "answer_index": 0, "explanation": "...", "supporting_quote": "...", "difficulty": "easy"}}

PASSAGE:
{passage}
"""

PROBLEM_PROMPT = """You write exam-standard multiple-choice PROBLEMS for Ethiopian Grade 9-12 students preparing for the
national exam (ESSLCE). The textbook passage below shows the formulas, laws, rules and methods this part of the course
teaches. Write problems that make a student APPLY them, the way the national exam does.

Write {n} problems. Rules:
- Each problem is a calculation, or an application of a formula, law or rule from the passage to a new situation.
  Never ask for a stated fact or a definition. If the passage has a worked example, do not copy it: change the
  situation and the numbers.
- Match the national exam: at least two of every three problems need two or more steps (find one quantity and use it
  to find the one asked for, or combine two ideas from the passage). At most one in three may be a single step.
- Choose numbers that give the clean answers exam questions have (whole numbers, simple fractions, or values to 2 or
  3 significant figures). Use SI units unless the passage uses others. Give every value the problem needs in the
  problem itself, including any constant (for example "take g = 10 m/s^2").
- Exactly 4 options and exactly ONE correct option. Each wrong option must be the result of a specific common mistake
  (the wrong formula, a skipped step, a unit not converted, a sign error, a square instead of a square root), so a
  student who makes that mistake finds their answer among the options. Write all four options in the same form: a
  number, then a space, then the unit (for example "12 m/s"), or an exact expression such as \\(\\frac{{3}}{{4}}\\).
- The problem must make sense on its own, as printed in an exam with no reading beside it. NEVER use the words
  passage, text, excerpt, paragraph, context, reading, "above" or "provided".
- Write mathematics in LaTeX between \\( and \\), for example \\(v = u + at\\).
- "supporting_quote": copied character for character from the passage (6 to 40 words): the sentence that states the
  formula, law, rule or method the problem applies. It proves the method, not the final number.
- "explanation": the full worked solution, for a student to learn from (at most 2000 characters): name the rule from
  the textbook, then each step as a short sentence with its formula in LaTeX, then the result, then one sentence on
  the mistake that leads to the most tempting wrong option. The options will be shuffled, so NEVER refer to an option
  by letter, number or position. Call the source "the textbook".
- "verification_code": a short Python script that uses ONLY sympy, math and fractions, works the answer out from the
  numbers in the problem by its own calculation, and prints ONLY the result on its last line: the number in the
  options' unit (for example 12 or 14.7), or an exact sympy expression (for example 3/4 or sqrt(2)/2). It is run, and
  the question is dropped unless its result matches the correct option and no other option.
- "difficulty": "medium" for one step, "hard" for two or more.

Reply with a JSON array only, no other text. Each item:
{{"kind": "problem", "question": "...", "options": ["...", "...", "...", "..."], "answer_index": 0, "explanation": "...", "supporting_quote": "...", "verification_code": "...", "difficulty": "hard"}}

PASSAGE:
{passage}
"""

APPLICATION_PROMPT = """You write exam-standard multiple-choice questions for Ethiopian Grade 9-12 students preparing for
the national exam (ESSLCE). The textbook passage below teaches facts, principles, processes and causes. Write
questions that make a student USE them, the way the national exam does, not repeat them.

Write {n} questions. Rules:
- Each question puts what the passage teaches to work in one of these ways:
  * a situation the passage does not describe (an organism, a region, a market, an event, a person's choice) that the
    student must classify, explain or predict with a principle from the passage;
  * a cause or a consequence the student must work out from the process or events the passage describes;
  * four statements to judge, of which exactly one is correct ("Which of the following is correct about ...?"), each
    wrong statement a specific misconception;
  * a comparison of two things the passage describes separately.
  Never ask for a definition, a name or a date that can be found by reading one sentence of the passage, and do not
  turn a passage sentence into a question by removing a word from it: write the situation in your own words.
- Match the national exam: at least two of every three questions need the student to combine two ideas or to apply a
  principle to the new situation. At most one in three may ask to recognise a single stated idea in new words.
- The correct answer must follow from the passage and ordinary reasoning alone. Do not rely on facts the passage does
  not give.
- Exactly 4 options and exactly ONE correct option. Wrong options must be plausible: each one a specific
  misunderstanding a student could have, similar in length to the correct one.
- The question must make sense on its own, as printed in an exam with no reading beside it. NEVER use the words
  passage, text, excerpt, paragraph, context, reading, "above" or "provided". Do not use "all of the above", "none of
  the above" or "both A and B".
- "supporting_quote": copied character for character from the passage (6 to 40 words): the sentence that states the
  fact, principle or process the question applies.
- "explanation": 3 to 5 sentences a student can learn from: state the principle from the textbook, show how it
  applies to the situation in the question, then say why the most tempting wrong option is not right. The options
  will be shuffled, so NEVER refer to an option by letter, number or position. Call the source "the textbook".
- "difficulty": "medium" for recognising one idea in new words, "hard" for applying or combining.

Reply with a JSON array only, no other text. Each item:
{{"kind": "application", "question": "...", "options": ["...", "...", "...", "..."], "answer_index": 0, "explanation": "...", "supporting_quote": "...", "difficulty": "hard"}}

PASSAGE:
{passage}
"""

# the writer rules for each question kind (practice/validate.py VALID_KINDS)
WRITER_PROMPTS = {"concept": GENERATE_PROMPT, "problem": PROBLEM_PROMPT, "application": APPLICATION_PROMPT}

SOLVE_PROMPT = """Answer each multiple-choice question using the passage below. Each question is marked with its kind:
- [concept]: the answer must be stated in the passage or follow directly from it. Do not use outside knowledge.
- [problem]: a calculation, or an application of a formula, law or rule the passage teaches. Solve it yourself, step
  by step, with that rule, the values the problem gives and ordinary mathematics.
- [application]: a situation, cause, consequence, comparison or set of statements that uses what the passage teaches.
  Apply the passage's principle to it with ordinary reasoning. Do not use facts the passage does not give.
For each question, first write your working: for a concept question 1 to 3 sentences naming what the passage says
that settles it; for a problem your own working with the numbers; for an application question 2 to 4 sentences
naming the principle from the passage and how it settles the question. Then give the number (0-3) of the correct option,
and the question's level: "recall" (a stated fact), "one_step" (one rule applied once, or one inference) or
"multi_step" (two or more steps, or two ideas combined). Give -1 when the passage does not settle a concept or
application question, or when a question is unclear, has no correct option or has more than one.
Reply with a JSON array only, one object per question, in order:
[{{"working": "...", "answer": 2, "level": "one_step"}}]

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


def solver_answer(item) -> tuple[int, str, str] | None:
    """(answer, working, level) from one item of a blind solver's reply, or None when it is unusable. Shared by the
    model solver (blind_solve) and the checker agents' answer files (scripts/agent_questions.py)."""
    if not isinstance(item, dict):
        return None
    answer, working, level = item.get("answer"), item.get("working"), item.get("level")
    if isinstance(answer, bool) or not isinstance(answer, int) or not -1 <= answer <= 3:
        return None
    if answer != -1 and level not in LEVEL_DIFFICULTY:
        return None
    return answer, working.strip() if isinstance(working, str) else "", level


def blind_solve(llm, passage: str, questions: list[dict]) -> list[tuple[int, str, str] | None]:
    """(answer, working, level) chosen by a second call that sees no keys, per question.
    None = unusable reply for that question."""
    listing = "\n\n".join(
        f"{i + 1}. [{q['kind']}] {q['question']}\n"
        + "\n".join(f"   {j}) {o}" for j, o in enumerate(q["options"]))
        for i, q in enumerate(questions)
    )
    data = parse_json_array(
        _ask(llm, SOLVE_PROMPT.format(passage=passage, questions=listing))
    )
    if data is None or len(data) != len(questions):
        return [None] * len(questions)
    return [solver_answer(item) for item in data]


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


def verify_problem(q: dict) -> str | None:
    """Run a problem question's verification code (utils/calc_check.py) and require that its printed result is the
    keyed option's value and no other option's. Returns the reason to drop the question, or None to keep it; a kept
    question carries the result as "verification_output"."""
    computed = run_verification_code(q["verification_code"])
    if computed is None:
        return "verification code failed, printed nothing or is not allowed"
    matches = matching_options(computed, q["options"])
    if q["answer_index"] not in matches:
        return "verification code result does not match the keyed option"
    if len(matches) > 1:
        return "verification code result matches more than one option"
    q["verification_output"] = computed
    return None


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
        if q["kind"] == "problem":
            problem = verify_problem(q)
            if problem:
                reject(problem, q)
                continue
        seen.append(dup_key(q["question"], q["options"], q["answer_index"]))
        candidates.append(q)
    return candidates


def accept_solved(candidates: list[dict], answers: list, reject: Rejections) -> list[dict]:
    """Steps 3-4 once the blind solver has answered: keep a question only when the solver, which saw no key, picked
    the keyed option; then shuffle its options. answers[i] is (answer, working, level), or None for an unusable
    reply. The solver's level, not the writer's own label, sets the stored difficulty."""
    accepted = []
    for q, solved in zip(candidates, answers):
        answer, check_working, level = solved if solved is not None else (None, "", None)
        if answer is None:
            reject("blind solver reply unusable", q)
        elif answer == -1:
            reject("blind solver: passage cannot answer it", q)
        elif answer != q["answer_index"]:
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
                    "kind": q["kind"],
                    "verification_code": q["verification_code"].strip() if q["kind"] == "problem" else None,
                    "level": level,
                    "difficulty": LEVEL_DIFFICULTY[level],
                    "content_hash": h,
                    "check_working": check_working,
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

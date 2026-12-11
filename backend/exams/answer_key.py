"""The answer key of an ESSLCE question, in one place.

Most questions have one correct printed option, stored as answer_index. Some printed questions are faulty,
and those carry printed_issue instead (answer_index stays NULL):

    {"kind": "no_correct_option", "correct_answer": "562.5 nm"}
        none of the printed options is right; any choice is marked wrong, and the student is told the
        correct answer after answering.
    {"kind": "multiple_correct", "accepted": [1, 3]}
        more than one printed option is right (including two identically printed options); any of them is
        marked correct, and the student is told which ones after answering.

Every grader, every response that reveals the key, and every prompt that states the key goes through this
module, so a printed_issue question is graded and described the same way everywhere.
"""

LETTERS = "ABCD"
NO_CORRECT_OPTION = "no_correct_option"
MULTIPLE_CORRECT = "multiple_correct"


def issue_kind(q) -> str | None:
    return (getattr(q, "printed_issue", None) or {}).get("kind")


def has_key(q) -> bool:
    """The question can be graded: a single key, or a recorded printing problem."""
    return issue_kind(q) in (NO_CORRECT_OPTION, MULTIPLE_CORRECT) or q.answer_index is not None


def correct_indices(q) -> list[int]:
    kind = issue_kind(q)
    if kind == NO_CORRECT_OPTION:
        return []
    if kind == MULTIPLE_CORRECT:
        return sorted(q.printed_issue["accepted"])
    return [] if q.answer_index is None else [q.answer_index]


def is_correct(q, chosen_index: int) -> bool:
    return chosen_index in correct_indices(q)


def single_key(q) -> int | None:
    """The one correct option, or None for a printed_issue question. For callers that only make sense
    with exactly one correct option (a Telegram quiz poll, a derivation checked against one value)."""
    return None if issue_kind(q) else q.answer_index


def _join_letters(indices: list[int]) -> str:
    letters = [LETTERS[i] for i in indices]
    return letters[0] if len(letters) == 1 else ", ".join(letters[:-1]) + " and " + letters[-1]


def answer_note(q) -> str | None:
    """What the student is told after answering a faulty printed question; None for a normal one."""
    kind = issue_kind(q)
    if kind == NO_CORRECT_OPTION:
        return (
            "None of the printed options is correct (a printing error in the exam paper). "
            f"The correct answer is {q.printed_issue['correct_answer']}."
        )
    if kind == MULTIPLE_CORRECT:
        idx = correct_indices(q)
        both = "Both" if len(idx) == 2 else "All of"
        return f"{both} {_join_letters(idx)} are correct as printed in the exam paper, so any of them is accepted."
    return None


def key_text(q) -> str:
    """The key stated in words, for a prompt that explains or discusses the question."""
    kind = issue_kind(q)
    options = q.options or []
    if kind == NO_CORRECT_OPTION:
        return f"none of the printed options is correct; the correct answer is {q.printed_issue['correct_answer']}"
    if kind == MULTIPLE_CORRECT:
        return " and ".join(f"{LETTERS[i]}) {options[i]}" for i in correct_indices(q)) + " (each is correct as printed)"
    if q.answer_index is None:
        return "(not yet keyed)"
    return f"{LETTERS[q.answer_index]}) {options[q.answer_index]}"


def printed_answer(q) -> str:
    """The correct answer as text (not a letter: printed booklets shuffle the options), for a reply that
    shows only the answer. Identically printed options are named once."""
    if issue_kind(q) == NO_CORRECT_OPTION:
        return q.printed_issue["correct_answer"]
    texts = list(dict.fromkeys((q.options or [])[i] for i in correct_indices(q)))
    return " / ".join(texts)

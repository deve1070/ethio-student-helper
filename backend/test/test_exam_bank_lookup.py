"""Unit test of exams/bank_lookup.py: a past-paper question is returned only when it is close, servable, all
its options are in the student's text and no number differs. A fake vector store returns fixed
(doc, distance) hits and a fake session returns the questions, so no database or embedding model is used.
Run from backend/:   python test/test_exam_bank_lookup.py"""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exams import bank_lookup as B

failures = 0


def check(name, cond):
    global failures
    if not cond:
        failures += 1
        print("FAIL:", name)


PAPER = SimpleNamespace(subject="chemistry", year_ec=2008, year_gc=2016, exam_kind="national",
                        title="Chemistry National Exam 2008 E.C.")


def question(qid, stem, options, answer_index=1, status="approved", explanation=None, item_no=23):
    return SimpleNamespace(id=qid, stem=stem, options=options, answer_index=answer_index, review_status=status,
                           has_diagram=False, item_no=item_no, paper=PAPER, explanation=explanation, passage=None)


class FakeStore:
    def __init__(self, hits):
        self.hits = hits

    def similarity_search_with_score(self, text, k, filter):
        assert filter == {"subject": "chemistry"}
        return [(SimpleNamespace(metadata={"question_id": q.id}), d) for q, d in self.hits][:k]


class FakeDB:
    def __init__(self, qs):
        self.by_id = {q.id: q for q in qs}

    def get(self, model, qid):
        return self.by_id.get(qid)


def find(text, hits):
    bank = B.ExamBank.__new__(B.ExamBank)  # skip __init__: no embedding model, no database
    bank.vector_store = FakeStore(hits)
    return bank.find(FakeDB([q for q, _ in hits]), text, "chemistry")


GAS = question(1, "A gas occupies 100 L at 27 °C and 750 torr. What is its volume at 200 torr?",
               ["26.7 L", "375 L", "100 L", "250 L"])
GAS_TEXT = ("23. A gas occupies 100 L at 27 °C and 750 torr. What is its volume at 200 torr?\n"
            "A. 26.7 L  B. 375 L  C. 100 L  D. 250 L")

check("exact past question found", find(GAS_TEXT, [(GAS, 0.01)]) is GAS)
check("photo with the paper's year in the header still found", find("ESSLCE 2008\n" + GAS_TEXT, [(GAS, 0.03)]) is GAS)
check("one stem number changed: not found", find(GAS_TEXT.replace("750 torr", "760 torr"), [(GAS, 0.005)]) is None)
# the old value 3 also appears in an option: a stem-only check would miss that it was changed in the stem
lines = question(8, "Find the slope of the line through (1, 3) and (2, 5).", ["1", "2", "3", "4"])
lines_text = "Find the slope of the line through (1, 3) and (2, 5). A. 1 B. 2 C. 3 D. 4"
check("exact question with a number shared by an option found", find(lines_text, [(lines, 0.0)]) is lines)
check("stem number changed to a value an option also has: not found",
      find(lines_text.replace("(1, 3)", "(1, 4)"), [(lines, 0.003)]) is None)
check("an extra number not in the question: not found", find(GAS_TEXT.replace("27 °C", "27 °C and 3 mol"), [(GAS, 0.01)]) is None)
check("options missing (stem typed alone): not found", find(GAS_TEXT.split("\n")[0], [(GAS, 0.01)]) is None)
check("too far: not found", find(GAS_TEXT, [(GAS, B.MATCH_DISTANCE + 0.01)]) is None)

draft = question(2, GAS.stem, GAS.options, status="needs_review")
check("unapproved question skipped", find(GAS_TEXT, [(draft, 0.0)]) is None)
check("next candidate tried after an unapproved one", find(GAS_TEXT, [(draft, 0.0), (GAS, 0.01)]) is GAS)
unkeyed = question(3, GAS.stem, GAS.options, answer_index=None)
check("question with no answer skipped", find(GAS_TEXT, [(unkeyed, 0.0)]) is None)

# same stem, different options: only the one whose options the student wrote matches
noble_a = question(4, "Which of the following is a noble gas?", ["Neon", "Nitrogen", "Oxygen", "Hydrogen"], 0)
noble_b = question(5, "Which of the following is a noble gas?", ["Chlorine", "Argon", "Fluorine", "Sodium"], 1)
text_b = "Which of the following is a noble gas? A) Chlorine B) Argon C) Fluorine D) Sodium"
check("shared stem: the question with the student's options is chosen", find(text_b, [(noble_a, 0.0), (noble_b, 0.0)]) is noble_b)

# a long option may carry an OCR slip
cell = question(6, "What is the function of the mitochondria in a cell?",
                ["It produces energy for the cell", "It stores genetic material", "It makes proteins", "It digests waste"])
ocr = ("What is the function of the mitochondria in a cell? A. It produces energv for the cell "
       "B. It stores genetic material C. It makes proteins D. It digests waste")
check("long option with an OCR slip still matches", find(ocr, [(cell, 0.02)]) is cell)

# the answer shown: source, the option's text (not its letter), the stored explanation
shown = B.answer_text(question(7, GAS.stem, GAS.options, answer_index=3, explanation="Boyle's law: P1V1 = P2V2."))
check("answer text", "Chemistry National Exam 2008 E.C. (question" in shown and "**Answer:** 250 L" in shown
      and "Boyle's law" in shown and "D)" not in shown)

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)

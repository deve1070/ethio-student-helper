"""The ESSLCE feedback screen's "why did my choice look right" note and the question screen's printed directions
(esslce_flow.py), with a fake API.
Run from the repo root:   backend/venv/bin/python telegram_bot/test_esslce_why_wrong.py"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-token")
os.environ["BOT_DATA_DIR"] = tempfile.mkdtemp()

from telegram_bot.esslce_flow import EsslceSession  # noqa: E402
from telegram_bot.practice_flow import FlowError  # noqa: E402

NOTE = {"chosen_index": 0, "tempting": "Both are noble gases.", "wrong": "Argon is in period 3, not period 2."}


class FakeApi:
    calls = 0
    result = None  # what esslce_answer grades the next answer as

    def esslce_why_wrong(self, uid, qid, idx):
        FakeApi.calls += 1
        return {**NOTE, "chosen_index": idx}

    def esslce_answer(self, uid, qid, idx, mode):
        return self.result


q = {"id": 41, "stem": "Which noble gas is in period 2?", "options": ["Argon", "Neon", "Helium", "Krypton"]}
wrong = {"is_correct": False, "correct_indices": [1], "answer_note": None, "explanation": "Neon has two shells.", "supporting_quote": None,
         "explanation_image_base64": None, "why_wrong": None}

s = EsslceSession(FakeApi(), 7)
s.mode = "practice"


def answer(question, chosen, result):
    """The feedback screen for one answer, through the same path a button tap takes."""
    s.api.result, s.current = result, question
    s.answered_ids.discard(question["id"])
    return s.handle(f"ea|{question['id']}|{chosen}")


scr = answer(q, 0, wrong)
assert scr.buttons[0] == [("🤔 Why did A look right?", "ew|41|0")], scr.buttons
assert scr.text == "❌ Not quite. The correct answer is B.\n\nA) Argon  ❌ (your answer)\nB) Neon  ✅\n\nWhy: Neon has two shells.", scr.text
assert scr.buttons[-1] == [("■ End practice", "ex")]
why = s.handle("ew|41|0")
assert why.text.startswith(scr.text) and "🤔 Why A looked right: Both are noble gases.\nWhy it's wrong: Argon is in period 3" in why.text, why.text
assert why.buttons == scr.buttons[1:] and why.image_base64 is None  # text only: the photos were already sent
try:
    s.handle("ew|41|0")
    raise SystemExit("a second tap should be refused")
except FlowError:
    pass

stored = answer(q, 2, {**wrong, "why_wrong": {**NOTE, "chosen_index": 2}})
assert "🤔 Why C looked right:" in stored.text and "ew|" not in str(stored.buttons) and FakeApi.calls == 1

right = answer(q, 1, {**wrong, "is_correct": True})
assert "ew|" not in str(right.buttons) and "🤔" not in right.text

# a long explanation is cut, and "Full explanation" adds the rest to the same message
long = answer(q, 1, {**wrong, "is_correct": True, "explanation": "shell " * 150})
assert long.buttons[0] == [("📖 Full explanation", "ef|41")] and long.text.count("shell") < 80
full = s.handle("ef|41")
assert full.text.count("shell") == 150 and "ef|" not in str(full.buttons) and full.image_base64 is None

# the question screen carries the printed directions, so a conversation item is not a bare statement
s.subject = "english"
s.queue = [{"id": 42, "item_no": 3, "stem": "Fantahun: Why was he arrested?\nShimelis: ______",
            "options": ["a", "b", "c", "d"], "section": "Directions: complete the dialogue."}]
ask = s._question_screen()
assert "📋 Directions: complete the dialogue.\n\nFantahun:" in ask.text, ask.text
assert ask.text.startswith("Question 3 · English") and "Item" not in ask.text
s.queue = [{"id": 43, "item_no": 4, "stem": "Plain", "options": ["a", "b", "c", "d"]}]
assert "📋" not in s._question_screen().text
# ---- ESSLCE, model and pilot exams are separate sections: the section is chosen first and every read sends it
PAPERS = [{"id": 1, "title": "Chemistry National Exam 2015 E.C.", "exam_kind": "national", "ready_for_students": 80},
          {"id": 2, "title": "Chemistry Pilot Exam 2016 E.C. (booklet 016)", "exam_kind": "pilot", "ready_for_students": 80},
          {"id": 3, "title": "Chemistry Model Exam 2015 E.C. (Addis Ababa Education Bureau)", "exam_kind": "model", "ready_for_students": 79}]


class SectionApi:
    def __init__(self):
        self.kinds = []

    def esslce_subjects(self, uid, kind):
        self.kinds.append(kind)
        return {"subjects": [{"subject": "chemistry", "questions": 80}]}

    def esslce_papers(self, uid, kind, subject):
        self.kinds.append(kind)
        return {"papers": [p for p in PAPERS if p["exam_kind"] == kind]}


api = SectionApi()
ps = EsslceSession(api, 7)
sections = ps.start()
assert [b[0] for b in sections.buttons] == [("Past national exams", "esk|national"), ("Model exams", "esk|model"),
                                            ("Pilot exams", "esk|pilot")], sections.buttons
try:
    ps.handle("em|exam")  # no section chosen yet: a stale menu, never a mixed list
    raise AssertionError("em| without a section should be rejected")
except FlowError:
    pass
modes = ps.handle("esk|model")
assert modes.text.startswith("Model exams") and modes.buttons[-1][0] == ("‹ Back", "esk|back")
subjects = ps.handle("em|exam")
assert subjects.buttons[0][0] == ("Chemistry (80)", "es|0") and subjects.buttons[-1][0] == ("‹ Back", "esk|model")
papers = ps.handle("es|0")
from telegram_bot.practice_flow import clip  # noqa: E402

assert [b[0] for b in papers.buttons] == [(f"{clip(PAPERS[2]['title'], 52)} (79)", "ep|0"), ("‹ Back", "em|exam")]
assert "model exams" in papers.text and ps.papers[0]["id"] == 3
assert api.kinds == ["model", "model"], api.kinds  # every read named the model section
assert ps.handle("esk|back").buttons == sections.buttons


# ---- practice menu: four main choices, the rest under More…, and Back returns to the subject's menu
pm = EsslceSession(api, 7)
pm.handle("esk|national")
pm.handle("em|practice")
menu = pm.handle("es|0")
assert [r[0][1] for r in menu.buttons] == ["epc|mixed", "epc|year", "epc|unit", "epc|incorrect", "epc|more", "em|practice"]
more = pm.handle("epc|more")
assert [r[0][0] for r in more.buttons] == ["🎯 Question type", "🔁 Questions to review today", "📊 My progress", "‹ Back"]
assert pm.handle("epc|menu").buttons == menu.buttons


# ---- full exam: End asks first; the summary lists the wrong question numbers and offers to practise them
class ExamApi(SectionApi):
    def __init__(self):
        super().__init__()
        self.next_args = []

    def esslce_next(self, uid, kind, subject, **kw):
        self.next_args.append(kw)
        if kw.get("paper_id"):
            return {"questions": [{"id": 100 + i, "item_no": i + 1, "stem": f"Q{i}", "options": ["a", "b", "c", "d"]}
                                  for i in range(4)]}
        return {"questions": [{"id": 200, "item_no": 7, "stem": "again", "options": ["a", "b", "c", "d"]}]}

    def esslce_answer(self, uid, qid, idx, mode):
        return {"is_correct": idx == 0, "correct_indices": [0], "explanation": "x"}

    def esslce_exam_summary(self, uid, paper_id):
        return {"correct": 1, "total_eligible": 4,
                "results": [{"item_no": 1, "is_correct": True}, {"item_no": 2, "is_correct": False}]}


ex = EsslceSession(ExamApi(), 7)
ex.handle("esk|national")
ex.handle("em|exam")
ex.handle("es|0")
first = ex.handle("ep|0")
assert first.buttons[-1] == [("■ End exam", "ex")]
ex.handle("ea|100|0")
ex.handle("ea|101|2")
confirm = ex.handle("ex")
assert confirm.text == "End the exam now? You answered 2 of 4." and [r[0][1] for r in confirm.buttons] == ["exc", "exy"]
back_in = ex.handle("exc")
assert back_in.text.startswith("Question 3") and ex.current["id"] == 102  # the same question, nothing lost
ex.handle("ex")
summary = ex.handle("exy")
assert "1 of 4 correct (25%)" in summary.text and "Not answered: 2 (counted as wrong)" in summary.text
assert "Wrong: 2" in summary.text and "Item" not in summary.text, summary.text
assert summary.buttons[0] == [("📖 Review my wrong answers", "erv")]
review = ex.handle("erv")
assert ex.mode == "practice" and ex.api.next_args[-1]["incorrect_only"] is True and review.text.startswith("Question 7")
stop = ex.handle("ex")  # practice now: no confirmation, and buttons to go on
assert stop.text.startswith("■ Practice finished.") and stop.buttons[0] == [("▶ Practise again", "eag")]

print("ESSLCE WHY-WRONG TESTS PASSED")

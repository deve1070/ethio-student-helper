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

    def esslce_why_wrong(self, uid, qid, idx):
        FakeApi.calls += 1
        return {**NOTE, "chosen_index": idx}


q = {"id": 41, "stem": "Which noble gas is in period 2?", "options": ["Argon", "Neon", "Helium", "Krypton"]}
wrong = {"is_correct": False, "correct_indices": [1], "answer_note": None, "explanation": "Neon has two shells.", "supporting_quote": None,
         "explanation_image_base64": None, "why_wrong": None}

s = EsslceSession(FakeApi(), 7)
scr = s._feedback_screen(q, 0, wrong)
assert scr.buttons[0] == [("🤔 Why did A look right?", "ew|41|0")], scr.buttons
why = s.handle("ew|41|0")
assert why.text.startswith(scr.text) and "🤔 Why A looked right: Both are noble gases.\nWhy it's wrong: Argon is in period 3" in why.text, why.text
assert why.buttons == scr.buttons[1:] and why.image_base64 is None  # text only: the photos were already sent
try:
    s.handle("ew|41|0")
    raise SystemExit("a second tap should be refused")
except FlowError:
    pass

stored = s._feedback_screen(q, 2, {**wrong, "why_wrong": {**NOTE, "chosen_index": 2}})
assert "🤔 Why C looked right:" in stored.text and "ew|" not in str(stored.buttons) and FakeApi.calls == 1

right = s._feedback_screen(q, 1, {**wrong, "is_correct": True})
assert "ew|" not in str(right.buttons) and "🤔" not in right.text

# the question screen carries the printed directions, so a conversation item is not a bare statement
s.subject = "english"
s.queue = [{"id": 42, "item_no": 3, "stem": "Fantahun: Why was he arrested?\nShimelis: ______",
            "options": ["a", "b", "c", "d"], "section": "Directions: complete the dialogue."}]
ask = s._question_screen()
assert "📋 Directions: complete the dialogue.\n\nFantahun:" in ask.text, ask.text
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
assert [b[0] for b in sections.buttons] == [("ESSLCE exams", "esk|national"), ("Model exams", "esk|model"),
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

print("ESSLCE WHY-WRONG TESTS PASSED")

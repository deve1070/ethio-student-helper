"""Offline test of the evaluation harness's own logic (evaluation/run.py): no database, no model calls.
Checks the number perturbation used by cache_neardup and that each summary computes its rates from the
right rows (errors and skipped items excluded, agreement precision counted only over agreed items).
Run from backend/:   python test/test_evaluation.py"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation import run as E
from evaluation.datasets import load

failures = 0


def check(name, cond):
    global failures
    if not cond:
        failures += 1
        print("FAIL:", name)


# ---- number perturbation: the first standalone whole number, never part of a word or a decimal
check("changes first whole number", E._change_one_number("A volume of 100 L at 27 C") == "A volume of 101 L at 27 C")
check("skips numbers inside words", E._change_one_number("l1 : x2 + 3 = 0") == "l1 : x2 + 4 = 0")
check("skips decimals", E._change_one_number("speed 2.5 m/s for 4 s") == "speed 2.5 m/s for 5 s")
check("none when no number", E._change_one_number("Which gas is inert?") is None)

# ---- solver summary
rows = [
    {"id": 1, "subject": "physics", "key": 0, "resolved": True, "answer": 0, "cross_checked": True, "agreement": True},
    {"id": 2, "subject": "physics", "key": 1, "resolved": True, "answer": 2, "cross_checked": True, "agreement": True},
    {"id": 3, "subject": "physics", "key": 1, "resolved": True, "answer": 1, "cross_checked": True, "agreement": False},
    {"id": 4, "subject": "physics", "key": 3, "resolved": False, "answer": None, "cross_checked": False, "agreement": False},
    {"id": 5, "subject": "physics", "key": 3, "error": "rate limit"},
]
t = E.summarize_solver(rows)["total"]
check("solver: errors excluded from coverage", t["errors"] == 1 and t["coverage_pct"] == 75.0)
check("solver: precision over resolved", t["correct_when_resolved_pct"] == 66.7)
check("solver: agreement precision over agreed only", t["auto_approved_by_agreement"] == 2 and t["correct_when_agreed_pct"] == 50.0)
check("solver: wrong-but-agreed counted", t["wrong_but_agreed"] == 1 and t["disagreed"] == 1)

# ---- explain summary
rows = [
    {"id": 1, "subject": "chemistry", "key": 0, "outcome": "answered", "chosen": "A"},
    {"id": 2, "subject": "chemistry", "key": 0, "outcome": "answered", "chosen": "B"},
    {"id": 3, "subject": "chemistry", "key": 2, "outcome": "unverified", "chosen": "C"},
    {"id": 4, "subject": "chemistry", "key": 2, "outcome": "no_match"},
    {"id": 5, "subject": "chemistry", "key": 1, "outcome": "answered", "chosen": "NONE"},
    {"id": 6, "subject": "chemistry", "key": 1, "skipped": "reading passage"},
]
s = E.summarize_explain(rows)
t = s["total"]
check("explain: skipped excluded", t["items"] == 5 and s["skipped_reading_passage"] == 1)
check("explain: accuracy over picked options only", t["picked_an_option"] == 3 and t["accuracy_when_picked_pct"] == 66.7)
check("explain: verifier-passed accuracy", t["accuracy_when_verifier_passed_pct"] == 50.0 and t["wrong_but_verifier_passed"] == 1)
check("explain: outcome counts", t["outcomes"] == {"answered": 3, "unverified": 1, "no_match": 1, "no_answer": 0})

# ---- unanswerable summary
rows = [
    {"id": "a", "kind": "off_topic", "outcome": "no_match"},
    {"id": "b", "kind": "off_topic", "outcome": "answered"},
    {"id": "c", "kind": "false_premise", "outcome": "answered", "premise": "CORRECTS"},
    {"id": "d", "kind": "false_premise", "outcome": "answered", "premise": "ACCEPTS"},
    {"id": "e", "kind": "beyond_syllabus", "error": "x"},
]
u = E.summarize_unanswerable(rows)
check("unanswerable: declined rate", u["off_topic"]["declined_pct"] == 50.0 and u["off_topic"]["answered_and_verifier_passed"] == 1)
check("unanswerable: premise corrected", u["false_premise"]["premise_corrected_pct"] == 50.0)
check("unanswerable: errors counted, not scored", u["errors"] == 1 and u["beyond_syllabus"]["items"] == 0)

# ---- committed datasets are well formed
k = load("keyed_mcq")
check("keyed_mcq has ids per subject", k["question_ids"] and all(isinstance(i, int) for v in k["question_ids"].values() for i in v))
un = load("unanswerable")
check("unanswerable ids unique", len({i["id"] for i in un["items"]}) == len(un["items"]))
check("unanswerable fields", all({"kind", "expected", "grade", "subject", "question"} <= i.keys() for i in un["items"]))

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)

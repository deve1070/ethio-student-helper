"""scripts/agent_questions.py: the screen step applies practice/generator.py's checks to questions written by an
agent (merging questions_1.json + questions_2.json), hides the answers from the checker's file, runs each problem
question's verification code, and the checker's answers decide what is kept (accept_solved)."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import agent_questions as aq  # noqa: E402
from practice.generator import Rejections, accept_solved  # noqa: E402

PASSAGE = ("Biogas is produced by bacteria and archaeans from organic matter in fermenters. "
           "Heating plant material and treating it with acid is both expensive and corrosive. ") * 2
GOOD = {"kind": "concept", "question": "Which microorganisms produce biogas in fermenters?",
        "options": ["Bacteria and archaeans", "Fungi that make cellulase", "Viruses that infect plants", "Green algae"],
        "answer_index": 0, "difficulty": "easy",
        "supporting_quote": "Biogas is produced by bacteria and archaeans from organic matter in fermenters.",
        "explanation": "The textbook states that biogas is produced by bacteria and archaeans from organic matter. "
                       "Fermenters hold that organic matter while these microbes break it down. "
                       "Fungi are tempting because they make cellulase, but the textbook does not name them as biogas makers."}
BAD_QUOTE = {**GOOD, "question": "What makes acid treatment costly?", "supporting_quote": "Acid is cheap and safe to use in every factory today."}

MOTION = ("The first equation of motion relates final velocity to initial velocity, acceleration and time: v = u + at. "
          "The distance covered under uniform acceleration is s = ut + (1/2)at^2, where u is the initial velocity. ")
PROBLEM = {"kind": "problem",
           "question": "A car starts from rest and accelerates uniformly at \\(2\\ \\text{m/s}^2\\) for 5 s. How far does it travel?",
           "options": ["25 m", "50 m", "10 m", "12.5 m"], "answer_index": 0, "difficulty": "hard",
           "supporting_quote": "The distance covered under uniform acceleration is s = ut + (1/2)at^2",
           "explanation": "The textbook gives \\(s = ut + \\frac{1}{2}at^2\\). The car starts from rest, so \\(u = 0\\). "
                          "Then \\(s = \\frac{1}{2}(2)(5)^2 = 25\\) m. Forgetting the half gives 50 m.",
           "verification_code": "from fractions import Fraction\nu, a, t = 0, 2, 5\nprint(u*t + Fraction(1, 2)*a*t**2)"}


def _book(work: Path, name: str, text: str, kind: str) -> Path:
    folder = work / name
    folder.mkdir()
    (folder / "passages.json").write_text(json.dumps({"grade": 12, "subject": name.split("_", 1)[1], "title": "X",
        "kind": kind, "passages": [{"id": "p1", "unit": "Unit 1: X", "section": None, "page_start": 28,
                                    "page_end": 28, "vector_ids": ["v1"], "text": text}]}))
    return folder


def test_screen_then_accept():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        folder = _book(work, "grade12_biology", PASSAGE, "concept")
        (folder / "questions_1.json").write_text(json.dumps({"p1": [GOOD]}))
        (folder / "questions_2.json").write_text(json.dumps({"p0": [BAD_QUOTE]}))
        aq.cmd_screen(argparse.Namespace(work=work, only=None))

        to_check = json.loads((folder / "to_check.json").read_text())
        assert list(to_check) == ["p1"] and to_check["p1"]["questions"] == [
            {"kind": "concept", "question": GOOD["question"], "options": GOOD["options"]}]
        assert "answer_index" not in json.dumps(to_check)  # the checker never sees the key
        screened = json.loads((folder / "screened.json").read_text())

        agree = accept_solved(screened["p1"], aq._answers([{"working": "stated", "answer": 0, "level": "recall"}]), Rejections())
        assert len(agree) == 1 and agree[0]["options"][agree[0]["answer_index"]] == "Bacteria and archaeans"
        assert agree[0]["difficulty"] == "easy" and agree[0]["kind"] == "concept"
        reject = Rejections()
        assert accept_solved(screened["p1"], aq._answers([{"working": "unsure", "answer": -1}]), reject) == []
        assert reject.counts["blind solver: passage cannot answer it"] == 1

        # a checker that gives the same reason for every question did not check them one by one
        assert aq.checked_one_by_one({"p1": [{"working": "Biogas comes from bacteria and archaeans.", "answer": 0}]})
        same = {"p1": [{"working": "The passage states this directly.", "answer": 0}] * 5}
        assert not aq.checked_one_by_one(same)


def test_problem_code_is_run():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        folder = _book(work, "grade12_physics", MOTION, "problem")
        # the code computes 16, which is none of the options
        wrong_key = {**PROBLEM, "question": "A cyclist leaves a junction at rest with uniform acceleration of 2 m/s^2. What distance does the cyclist cover in the first 4 seconds?",
                     "verification_code": "print(0*4 + 2*4**2/2)"}
        no_code = {**PROBLEM, "question": "Starting from rest, a train speeds up evenly at 2 m/s^2. Find the distance it covers in five seconds of motion.",
                   "verification_code": ""}
        # 25 matches "25 m" and the more precisely written "25.0 m"; the more precise one is the match, not the key
        ambiguous = {**PROBLEM, "question": "A ball rolls from rest down a slope with steady acceleration 2 m/s^2. What length of slope has it rolled after 5 s?",
                     "options": ["25 m", "25.0 m", "10 m", "50 m"]}
        (folder / "questions.json").write_text(json.dumps({"p1": [PROBLEM, wrong_key, no_code, ambiguous]}))
        aq.cmd_screen(argparse.Namespace(work=work, only=None))

        screened = json.loads((folder / "screened.json").read_text())["p1"]
        assert [q["question"] for q in screened] == [PROBLEM["question"]] and screened[0]["verification_output"] == "25"
        to_check = json.dumps(json.loads((folder / "to_check.json").read_text()))
        assert "verification_code" not in to_check and "Fraction" not in to_check  # the checker solves it itself

        kept = accept_solved(screened, aq._answers([{"working": "s = 0 + 1/2 * 2 * 25 = 25 m", "answer": 0,
                                                     "level": "multi_step"}]), Rejections())
        assert kept[0]["kind"] == "problem" and kept[0]["difficulty"] == "hard" and "Fraction" in kept[0]["verification_code"]

        # a problem run that is mostly recall is refused; a concept run is not held to that
        easy = {"p1": [{"level": "recall"}] * 3 + [{"level": "multi_step"}]}
        assert aq.too_easy_reason("problem", easy) and aq.too_easy_reason("concept", easy) is None
        assert aq.too_easy_reason("problem", {"p1": [{"level": "one_step"}, {"level": "multi_step"}]}) is None
        assert aq.too_easy_reason("application", easy)
        # an application writer gets the application rules and the exam standard; a problem writer the problem rules
        app_rules = aq.writer_rules("application", [{"stem": "Why did trade grow?", "options": ["a", "b", "c", "d"]}])
        assert "national exam standard" in app_rules and '"kind": "application"' in app_rules
        assert "verification_code" not in app_rules and "verification_code" in aq.writer_rules("problem")
        assert "application" in aq.checker_rules()


if __name__ == "__main__":
    test_screen_then_accept()
    test_problem_code_is_run()
    print("PASS agent_questions screen and accept")

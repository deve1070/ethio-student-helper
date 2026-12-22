"""scripts/agent_questions.py: the screen step applies practice/generator.py's checks to questions written by an
agent (merging questions_1.json + questions_2.json), hides the answers from the checker's file, and the checker's
answers decide what is kept (accept_solved)."""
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
GOOD = {"question": "Which microorganisms produce biogas in fermenters?",
        "options": ["Bacteria and archaeans", "Fungi that make cellulase", "Viruses that infect plants", "Green algae"],
        "answer_index": 0, "difficulty": "easy",
        "supporting_quote": "Biogas is produced by bacteria and archaeans from organic matter in fermenters.",
        "explanation": "The textbook states that biogas is produced by bacteria and archaeans from organic matter. "
                       "Fermenters hold that organic matter while these microbes break it down. "
                       "Fungi are tempting because they make cellulase, but the textbook does not name them as biogas makers."}
BAD_QUOTE = {**GOOD, "question": "What makes acid treatment costly?", "supporting_quote": "Acid is cheap and safe to use in every factory today."}


def test_screen_then_accept():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        folder = work / "grade12_biology"
        folder.mkdir()
        (folder / "passages.json").write_text(json.dumps({"grade": 12, "subject": "biology", "title": "Biology",
            "passages": [{"id": "p1", "unit": "Unit 1: X", "section": None, "page_start": 28, "page_end": 28,
                          "vector_ids": ["v1"], "text": PASSAGE}]}))
        (folder / "questions_1.json").write_text(json.dumps({"p1": [GOOD]}))
        (folder / "questions_2.json").write_text(json.dumps({"p0": [BAD_QUOTE]}))
        aq.cmd_screen(argparse.Namespace(work=work, only=None))

        to_check = json.loads((folder / "to_check.json").read_text())
        assert list(to_check) == ["p1"] and to_check["p1"]["questions"] == [{"question": GOOD["question"], "options": GOOD["options"]}]
        assert "answer_index" not in json.dumps(to_check)  # the checker never sees the key
        screened = json.loads((folder / "screened.json").read_text())

        agree = accept_solved(screened["p1"], aq._answers([{"reasoning": "stated", "answer": 0}]), Rejections())
        assert len(agree) == 1 and agree[0]["options"][agree[0]["answer_index"]] == "Bacteria and archaeans"
        reject = Rejections()
        assert accept_solved(screened["p1"], aq._answers([{"reasoning": "unsure", "answer": -1}]), reject) == []
        assert reject.counts["blind solver: passage cannot answer it"] == 1

        # a checker that gives the same reason for every question did not check them one by one
        assert aq.checked_one_by_one({"p1": [{"reasoning": "Biogas comes from bacteria and archaeans.", "answer": 0}]})
        same = {"p1": [{"reasoning": "The passage states this directly.", "answer": 0}] * 5}
        assert not aq.checked_one_by_one(same)


if __name__ == "__main__":
    test_screen_then_accept()
    print("PASS agent_questions screen and accept")

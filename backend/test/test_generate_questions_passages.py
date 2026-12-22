"""scripts/generate_questions.py passage choice: only lesson text under a real unit or chapter, never front matter
(a "Contents" or book-title unit) or garbled scan text, while chemical formulas still count as lesson text."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import generate_questions as g  # noqa: E402

LESSON = "Bacteria are single celled organisms that reproduce by binary fission. " * 4


def test_front_matter_and_garbled_text_are_skipped():
    rows = [
        ("Contents", "Contents", 2, 2, "contents", LESSON),
        ("BIOLOGY", None, 1, 1, "title", LESSON),
        ("Unit 2: Microorganisms", "2.1", 50, 50, "lesson", LESSON),
        ("Unit 2: Microorganisms", "2.1", 51, 51, "garbled", "2.1.4.REPFOdUCTION Of DA@CCOCIIA..csssscccccnnnnnn 53 " + LESSON),
        ("Chapter 3 Energy", "3.1", 60, 60, "chapter", LESSON),
    ]
    kept = sorted(v for p in g.build_passages(rows) for v in p["vector_ids"])
    assert kept == ["chapter", "lesson"]


def test_chemical_formulas_are_lesson_text():
    assert g.usable("PCl 5 + H 2 O gives H 3 PO 4 and HCl in this reaction, which the textbook explains step by step for students.")


WORKED = ("Example 2.3 A body starts from rest with a = 2 m/s^2. Find v after t = 5 s. Solution: v = u + at = 0 + 2 x 5 "
          "= 10 m/s. Then s = ut + 1/2 at^2 = 0 + 1/2 x 2 x 25 = 25 m. Check: v^2 = u^2 + 2as gives 100 = 0 + 2 x 2 x 25.")


def test_problem_layout_joins_pages_and_keeps_worked_examples():
    rows = [
        ("Unit 2: Motion", "2.1", 31, 31, "p31", LESSON),
        ("Unit 2: Motion", "2.2", 30, 30, "p30", LESSON),
        ("Unit 2: Motion", "2.3", 32, 32, "worked", WORKED),
    ]
    assert not g.usable(WORKED)  # too many digits and symbols for a concept passage
    concept = g.build_passages(rows)
    assert sorted(len(p["vector_ids"]) for p in concept) == [1, 1]  # one page each, the worked example left out
    problem = g.build_passages(rows, problems=True)
    # one window over consecutive pages of the unit, in page order, with the worked example kept
    assert [p["vector_ids"] for p in problem] == [["p30", "p31", "worked"]]
    assert problem[0]["page_start"] == 30 and problem[0]["page_end"] == 32


if __name__ == "__main__":
    test_front_matter_and_garbled_text_are_skipped()
    test_chemical_formulas_are_lesson_text()
    test_problem_layout_joins_pages_and_keeps_worked_examples()
    print("PASS generate_questions passages")

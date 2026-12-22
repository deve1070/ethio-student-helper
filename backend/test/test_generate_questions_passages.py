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


if __name__ == "__main__":
    test_front_matter_and_garbled_text_are_skipped()
    test_chemical_formulas_are_lesson_text()
    print("PASS generate_questions passages")

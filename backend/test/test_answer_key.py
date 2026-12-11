"""exams/answer_key.py: grading and the text that states the key, for a normal question and for printed
questions with no correct option or several. Run from backend/:   python test/test_answer_key.py"""

import os
import sys
from types import SimpleNamespace as Q

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exams import answer_key as K  # noqa: E402

normal = Q(options=["N2", "Ne", "O2", "H2"], answer_index=1, printed_issue=None)
unkeyed = Q(options=["a", "b", "c", "d"], answer_index=None, printed_issue=None)
twice = Q(options=["Had died", "Had died", "Dies", "Would die"], answer_index=None,
          printed_issue={"kind": "multiple_correct", "accepted": [1, 0]})
three = Q(options=["Surveyer", "likelihood", "occurrence", "unfortunately"], answer_index=None,
          printed_issue={"kind": "multiple_correct", "accepted": [1, 2, 3]})
none_right = Q(options=["1250 nm", "7200 nm", "2500 nm", "5625 nm"], answer_index=None,
               printed_issue={"kind": "no_correct_option", "correct_answer": "562.5 nm"})

assert [K.has_key(q) for q in (normal, unkeyed, twice, none_right)] == [True, False, True, True]
assert K.correct_indices(normal) == [1] and K.correct_indices(twice) == [0, 1] and K.correct_indices(none_right) == []
assert K.is_correct(normal, 1) and not K.is_correct(normal, 0)
assert K.is_correct(twice, 0) and K.is_correct(twice, 1) and not K.is_correct(twice, 2)
assert not any(K.is_correct(none_right, i) for i in range(4))
assert [K.single_key(q) for q in (normal, twice, none_right)] == [1, None, None]

assert K.answer_note(normal) is None
assert K.answer_note(twice).startswith("Both A and B are correct")
assert K.answer_note(three).startswith("All of B, C and D are correct")
assert K.answer_note(none_right) == ("None of the printed options is correct (a printing error in the exam paper). "
                                     "The correct answer is 562.5 nm.")
assert K.printed_answer(normal) == "Ne" and K.printed_answer(twice) == "Had died"  # identical options named once
assert K.printed_answer(none_right) == "562.5 nm"
assert K.key_text(normal) == "B) Ne" and K.key_text(unkeyed) == "(not yet keyed)"
assert "562.5 nm" in K.key_text(none_right) and K.key_text(twice).startswith("A) Had died and B) Had died")
print("ANSWER KEY TESTS PASSED")

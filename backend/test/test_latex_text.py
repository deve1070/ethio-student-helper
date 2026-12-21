"""utils/latex_text.py, the JSON repair in llm/client.py and scripts/clean_saved_notes.py.
Run from backend/:   python test/test_latex_text.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llm.client import parse_json_object  # noqa: E402
from utils.latex_text import clean_latex_text as clean  # noqa: E402

CASES = [
    # (what the model wrote, what is stored)
    ("\\(\x0crac{a}{b}\\)", r"\(\frac{a}{b}\)"),
    ("\\(2\times3\\)", r"\(2\times3\)"),
    ("Total = 250\\times240 = 60,000 Birr.", r"Total = \(250\times240\) = 60,000 Birr."),
    ("Cu → Cu^{2+} occurs there.", r"Cu → \(Cu^{2+}\) occurs there."),
    ("as \\(\\frac{part}{whole}\\times100\\%.\nNext line", "as \\(\\frac{part}{whole}\\times100\\%\\).\nNext line"),
    ("involved?\\\nSolution: x", "involved?\nSolution: x"),
    (r"\[\text{Zn | Zn^{2+}}\]", r"\[\mathrm{Zn\ |\ Zn^{2+}}\]"),
    ("(so v_0 = 5)", r"(so \(v_0\) = 5)"),
    (r"Max \(E = 1.18\,\text{V}. \] The end.", r"Max \(E = 1.18\,\text{V}. \) The end."),
    (r"Max \[E = 2 \) end", r"Max \[E = 2 \] end"),
    (r"bonds?\nSolution: \(a \ne b\) and \neq here", "bonds?\nSolution: \\(a \\ne b\\) and \\(\\neq\\) here"),
    # left alone
    (r"\(a_n = a_1 + (n-1)d\) and $x^2$ and \[\frac{1}{2}\]", None),
    (r"\begin{aligned}a &= b \\ c &= d\end{aligned}", None),
    ("The blank is _____ here, and \\_\\_\\_ too.", None),
    ("**Solution**: *Homo erectus*, 50% of 20 Birr.\n- item one\n- item two", None),
    ("See https://example.com/a_b^c and C:\\Program and snake_case", None),
    ("a\tb", None),
]
for raw, want in CASES:
    got = clean(raw)
    assert got == (raw if want is None else want), (raw, got)
    assert clean(got) == got, ("cleaning twice changed it", got)

# a LaTeX command written with ONE backslash inside JSON keeps its backslash; real line breaks and tabs stay
d = parse_json_object(r'{"a": "\(\frac{a}{b} \times \theta\)", "b": "x\ny\tz", "c": "\\(\\frac{1}{2}\\)", "d": "n = 5\nu = 20\nprint(n)"}')
assert d == {"a": r"\(\frac{a}{b} \times \theta\)", "b": "x\ny\tz", "c": r"\(\frac{1}{2}\)", "d": "n = 5\nu = 20\nprint(n)"}, d

from types import SimpleNamespace  # noqa: E402

from scripts.clean_saved_notes import clean_notes  # noqa: E402

bad = SimpleNamespace(id=1, subject="s", grade=9, unit="u", overview="ok", sections=[
    {"number": "1", "heading": "H", "summary": "Cu^{2+} ions", "examples": ["fine"], "citation": {"page": "3"}}])
good = SimpleNamespace(id=2, subject="s", grade=9, unit="u", overview="ok", sections=[{"number": "1", "heading": "H", "summary": "fine", "citation": None}])
good_sections = good.sections


class FakeDb:
    def query(self, _):
        return SimpleNamespace(order_by=lambda _: [bad, good])


assert clean_notes(FakeDb(), log=lambda _: None) == 1
assert bad.sections == [{"number": "1", "heading": "H", "summary": r"\(Cu^{2+}\) ions", "examples": ["fine"], "citation": {"page": "3"}}]
assert good.sections is good_sections, "a note that needs nothing must not be rewritten"

print("LATEX TEXT TESTS PASSED")

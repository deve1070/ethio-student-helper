"""utils/calc_check.py: running verification code, and matching its printed result to an option's text."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.calc_check import matching_options, option_value, results_match, run_verification_code  # noqa: E402

# the code runs in its own process and only sympy/math/fractions may be imported
assert run_verification_code("from fractions import Fraction\nprint(Fraction(3, 4) + Fraction(1, 2))") == "5/4"
assert run_verification_code("import os; print(os.getcwd())") is None
assert run_verification_code("while True: pass", timeout=1) is None

# the number before the unit, and the significant figures it was written with
assert option_value("12 m/s") == (12.0, 2)
assert option_value("\\(2.5 \\times 10^{3}\\) J") == (2500.0, 2)
assert option_value("1.5 × 10^-3 C") == (0.0015, 2)
assert option_value("45°") == (45.0, 2)
assert option_value("45\\(^{0}\\) from the horizontal") == (45.0, 2)  # a degree sign typed as a power, not 45 to the 0
assert option_value("53^\\circ") == (53.0, 2)
assert option_value("1,080 m") == (1080.0, 4)  # a thousands comma
assert option_value("$10\\text{ m/s}$") == (10.0, 2)
assert not results_match("14", "10 m/s")  # a whole number is exact, not rounded to one figure
assert option_value("\\(\\frac{3}{4}\\)") == (0.75, None)  # exact forms carry no rounding
assert abs(option_value("\\(4\\pi\\) N")[0] - 12.566370614359172) < 1e-9
# algebra and words are not numbers
for text in ("2x + 1", "2 + x", "x = 3", "Copper", "12m/s"):
    assert option_value(text) is None, text

# a rounded option accepts a result that rounds to it, at the option's own figures
assert results_match("14.7", "15 m/s")
assert not results_match("14.7", "15.0 J")
assert not results_match("12", "13 m/s")
assert results_match("2512", "\\(2.5 \\times 10^{3}\\) J")
# an exact option needs an exact result
assert results_match("3/4", "\\(\\frac{3}{4}\\)")
assert results_match("sqrt(2)/2", "\\(\\frac{\\sqrt{2}}{2}\\)")
assert not results_match("0.7071", "\\(\\frac{\\sqrt{2}}{2}\\)")
assert results_match("7/3", "7/3")
# code prints small numbers in e-notation; options write them in LaTeX
assert results_match("1.001001001001001e-07", "\\(1.0 \\times 10^{-7}\\)")
assert not results_match("1.001001001001001e-07", "\\(1.0 \\times 10^{-8}\\)")
assert results_match("5e-05", "\\(5.0 \\times 10^{-5}\\) mol")
assert option_value("19.9") == (19.9, 3) and results_match("19.93", "19.9") and results_match("39.8", "40")

# very small numbers are compared relative to their size
assert not results_match("1e-15", "\\(1 \\times 10^{-10}\\)") and results_match("1e-15", "\\(1 \\times 10^{-15}\\)")
assert matching_options("3.35e-23", ["\\(2.51 \\times 10^{-23}\\) cm^3", "\\(3.35 \\times 10^{-23}\\) cm^3", "\\(2.68 \\times 10^{-22}\\) cm^3"]) == [1]
# the most precisely written matching option decides
assert matching_options("35.5", ["36 amu", "35.5 amu", "36.5 amu", "72 amu"]) == [1]
assert matching_options("2.4", ["2.441 g/mL", "2.4 g/mL", "2.44 g/mL", "2 g/mL"]) == [1]
assert matching_options("14.7", ["15 m/s", "14 m/s", "16 m/s", "30 m/s"]) == [0]
assert matching_options("3/4", ["\\(\\frac{3}{4}\\)", "0.75", "1/2", "1"]) == [0]  # the exact form wins over its decimal
assert matching_options("25", ["25 m", "25.0 m", "10 m", "50 m"]) == [1]

print("PASS calc_check")

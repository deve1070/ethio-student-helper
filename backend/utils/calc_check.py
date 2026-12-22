"""Checks a calculation answer by running the code that derived it. An LLM or agent writes a short sympy/math/fractions
script that computes the result; run_verification_code executes it in a separate, resource-limited process and
results_match compares its printed result with an option's text. Shared by the exam pipeline (exams/store.py),
wrong-choice explanations (explanations/wrong_choice.py) and textbook problem questions (practice/generator.py).
"""

import ast
import re
import subprocess
import sys

# Defense in depth, not a full sandbox: paired with subprocess isolation, a timeout, cleared environment, and
# resource limits in run_verification_code. The code's source is our own chosen LLM, not an arbitrary public
# user, but it is still untrusted input and is never exec()'d in-process.
_ALLOWED_MODULES = {"sympy", "math", "fractions"}
_FORBIDDEN_NAMES = {
    "open", "eval", "exec", "compile", "__import__", "os", "sys", "subprocess", "socket",
    "input", "getattr", "setattr", "vars", "globals", "locals", "delattr", "memoryview", "breakpoint",
}


def code_is_safe(code: str) -> bool:
    """Static allowlist check run BEFORE any untrusted code is executed: only sympy/math/fractions may be
    imported, and no file/process/network/introspection primitive may even be referenced."""
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] not in _ALLOWED_MODULES for alias in node.names):
                return False
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in _ALLOWED_MODULES:
                return False
        elif isinstance(node, ast.Name) and node.id in _FORBIDDEN_NAMES:
            return False
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return False
    return True


def run_verification_code(code: str, timeout: float = 5.0) -> str | None:
    """Actually EXECUTES the LLM's derivation code in a separate process (never exec() in-process) and
    returns its last line of stdout, or None if it fails the static safety check, errors, times out, or
    prints nothing. The answer is trusted only if this independently matches a printed option - never on
    the LLM's say-so alone."""
    if not code_is_safe(code):
        return None
    kwargs = {}
    try:
        import resource

        def _limit():
            resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
            resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))

        kwargs["preexec_fn"] = _limit
    except ImportError:  # pragma: no cover - resource is POSIX-only
        pass
    try:
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True, text=True, timeout=timeout, env={}, **kwargs,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if result.returncode != 0:
        return None
    lines = [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]
    return lines[-1] if lines else None


def normalize_math_text(s: str) -> str:
    return re.sub(r"\s+", "", s)


# An option such as "12 m/s", "\\(2.5 \\times 10^{3}\\) J" or "45°" states a number followed by its unit. option_value
# reads that number and how many significant figures it was written with, because exam options are rounded
# ("15 m/s" for an exact 14.7): a computed result matches when it rounds to the option's figures.
_LATEX_SUBS = [
    (re.compile(r"\^\s*\{?\s*(?:0|o|\\circ)\s*\}?|°"), " "),  # a degree sign, often typed as a power: 45^{0}, 45^\circ
    (re.compile(r"(?<=\d),(?=\d{3}(?!\d))"), ""),  # a thousands comma: 1,080
    (re.compile(r"\\\(|\\\)|\\\[|\\\]|\$|\\left|\\right|\\[,;!]"), ""),
    (re.compile(r"\\(?:times|cdot)|×|·"), "*"),
    (re.compile(r"−"), "-"),
    (re.compile(r"\\pi|π"), "pi"),
]
_FRAC = re.compile(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}")
_SQRT = re.compile(r"\\sqrt\{([^{}]*)\}")
_POWER = re.compile(r"\^\{([^{}]*)\}")
_IMPLICIT = re.compile(r"(\d)\s*(pi|sqrt)")
_NUMBER_PREFIX = re.compile(r"^(?:\*\*|[0-9.\s+\-*/()]|sqrt|pi)+")
# a plain decimal, or a decimal times a power of ten: these are the forms that carry significant figures
_ROUNDED = re.compile(r"^\s*-?(\d+(?:\.\d+)?)\s*(?:\*\s*10\s*\*\*\s*\(?\s*-?\d+\s*\)?)?\s*$")


def _significant_figures(literal: str) -> int:
    """Every digit after the leading zeros counts, in a whole number too: an exam option of "10 m/s" means 10, so it
    must not accept a computed 14 as if it were rounded to one figure."""
    return max(len(literal.replace(".", "").lstrip("0")), 1)


def option_value(text: str) -> tuple[float, int | None] | None:
    """(value, significant figures) of the number an option states before its unit, or None when it does not start
    with a number. figures is None for an exact form (a fraction, a root, pi). A letter straight after the number
    ("2x + 1"), or an operator before a letter ("2 + x"), means an algebraic expression, so it gives None."""
    s = str(text).strip()
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s):  # e-notation as Python prints it: 1.001e-07
        return float(s), None
    for pattern, repl in _LATEX_SUBS:
        s = pattern.sub(repl, s)
    for _ in range(3):  # nested fractions and roots, innermost first
        s = _FRAC.sub(r"((\1)/(\2))", s)
        s = _SQRT.sub(r"sqrt(\1)", s)
    s = _IMPLICIT.sub(r"\1*\2", _POWER.sub(r"**(\1)", s).replace("^", "**"))
    m = _NUMBER_PREFIX.match(s)
    if not m:
        return None
    prefix, rest = m.group(0), s[len(m.group(0)):]
    number = prefix.rstrip(" +-*/")
    if not any(c.isdigit() for c in number) or number != prefix.rstrip():  # "2 + x": an operator before the rest
        return None
    if rest and (rest[0].isalpha() and not prefix.endswith(" ") or re.search(r"[=+<>]", rest)):
        return None
    try:
        import sympy

        value = sympy.sympify(number, locals={"sqrt": sympy.sqrt, "pi": sympy.pi})
        if not (value.is_number and value.is_real):
            return None
    except Exception:  # noqa: BLE001 - not a number after all
        return None
    rounded = _ROUNDED.match(number)
    return float(value.evalf()), (_significant_figures(rounded.group(1)) if rounded else None)


def _close(a: float, b: float) -> bool:
    """Equal up to floating-point error, relative to the numbers' size (1e-15 and 1e-10 are not equal)."""
    return a == b or abs(a - b) <= 1e-9 * max(abs(a), abs(b))


def _same_number(computed: float, option: float, figures: int | None) -> bool:
    if figures is None:
        return _close(computed, option)
    if computed == 0 or option == 0:
        return computed == option
    from math import floor, log10

    def round_to(x: float) -> float:
        return round(x, figures - 1 - floor(log10(abs(x))))

    return _close(round_to(computed), round_to(option))


def results_match(computed: str, option_text: str) -> bool:
    """Whether the result the verification code printed is the value the option states: the same text, an equal
    sympy expression, or the same number once rounded to the option's significant figures, with its unit ignored."""
    if normalize_math_text(computed) == normalize_math_text(option_text):
        return True
    try:
        import sympy

        if sympy.simplify(sympy.sympify(computed) - sympy.sympify(option_text)) == 0:
            return True
    except Exception:  # noqa: BLE001 - option text is often not a bare math expression at all
        pass
    a, b = option_value(computed), option_value(option_text)
    if a is None or b is None:
        return False
    return _same_number(a[0], b[0], b[1])


def matching_options(computed: str, options: list[str]) -> list[int]:
    """The options the computed result matches, keeping only the most precisely written ones: a result of 35.5 matches
    both "36 amu" (rounded) and "35.5 amu", and a student who works out 35.5 picks "35.5 amu", so only that one
    counts. An exact form (a fraction, a root) is the most precise of all."""
    matches = [i for i, option in enumerate(options) if results_match(computed, option)]

    def precision(i: int) -> float:
        parsed = option_value(options[i])
        return float("inf") if parsed is None or parsed[1] is None else parsed[1]

    best = max((precision(i) for i in matches), default=None)
    return [i for i in matches if precision(i) == best]

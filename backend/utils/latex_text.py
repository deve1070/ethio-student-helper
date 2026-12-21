"""Repairs the LaTeX formatting faults LLM-written text arrives with, so every formula reaches a client inside
delimiters its renderer understands (frontend MathText.tsx, mobile math_text.dart, exams/latex_render.py). Used on study
notes and worked explanations before they are stored. The wording is never changed, and cleaning twice changes nothing.
"""

import re

# Only these names count as LaTeX outside delimiters, so a file path such as C:\Program is left alone.
_COMMANDS = (
    "frac|dfrac|tfrac|sqrt|times|cdot|div|pm|mp|leq|geq|le|ge|neq|ne|approx|equiv|propto|infty|sum|prod|int|lim|log|ln|"
    "sin|cos|tan|sec|csc|cot|alpha|beta|gamma|delta|epsilon|varepsilon|theta|lambda|mu|nu|pi|rho|sigma|tau|phi|omega|"
    "Delta|Sigma|Omega|Phi|Theta|Lambda|Gamma|text|mathrm|mathbf|vec|bar|hat|overline|underline|circ|degree|angle|"
    "rightarrow|leftarrow|longrightarrow|leftrightarrow|Rightarrow|Leftrightarrow|to|cup|cap|subset|subseteq|in|notin|"
    "emptyset|forall|exists|left|right|partial|nabla|dots|ldots|cdots|binom"
)
# "\frac" written with one backslash inside JSON decodes to a form feed and "rac"; \b, \t and \r do the same.
_CONTROL = {"\x0c": ("f", "rac|orall"), "\x08": ("b", "eta|ar|inom|oxed|egin|ig[lr]?|ullet|oldsymbol"),
            "\t": ("t", "imes|ext|heta|an|anh|au|frac|o|riangle|herefore|ilde|op"),
            "\r": ("r", "ho|ight|ightarrow|angle|m")}
_CONTROL_FIXES = [(re.compile(re.escape(ch) + rf"(?=(?:{rest})(?![a-zA-Z]))"), "\\\\" + letter)
                  for ch, (letter, rest) in _CONTROL.items()]
_NEWLINE_COMMAND = re.compile(r"\n(?=(?:eq|abla|otin)(?![a-zA-Z]))")  # inside a formula only: \neq, \nabla, \notin
_DOUBLE_ESCAPED_NEWLINE = re.compile(r"\\n(?![a-zA-Z])")  # the two characters \ n, meant as a line break
# outside a formula "\n" is never a LaTeX command, except the few that the formula wrapping below still recognizes
_PLAIN_ESCAPED_NEWLINE = re.compile(r"\\n(?!(?:eq|e|abla|u|otin|ot|i|exists)(?![a-zA-Z]))")
_LINE_END_BACKSLASH = re.compile(r"(?<!\\)\\+[ \t]*(?=\n|$)")

_MATH = re.compile(
    r"\\begin\{(aligned|align)\}[\s\S]*?\\end\{\1\}|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$\$[\s\S]*?\$\$|\$[^$\n]*?\$")
# a formula opened with one form and closed with the other: "\( ... \]" or "\[ ... \)"
_MISMATCHED = re.compile(r"\\\(((?:(?!\\[()\[\]]).)*?)\\\]|\\\[((?:(?!\\[()\[\]])[\s\S])*?)\\\)")
_UNCLOSED_INLINE = re.compile(r"\\\(((?:(?!\\\(|\\\)|\n).)*?)([.,;:]?[ \t]*)(?=\n|\\\(|$)")

_BRACES = r"\{(?:[^{}\n]|\{(?:[^{}\n]|\{[^{}\n]*\})*\})*\}"
_TOKEN = re.compile(rf"(?:{_BRACES}|\\[a-zA-Z]+|\\[,;!%]|[^\s\\{{}}*])+")
_IS_MATH = re.compile(rf"\\(?:{_COMMANDS})(?![a-zA-Z])|[\w)\]}}]\^[\w{{+\-(]|(?<![\w/.])[A-Za-z]_[\w{{]")
_TEXT_WITH_SCRIPT = re.compile(r"\\text\{((?:[^{}]|\{[^{}]*\})*)\}")


def _fix_formula(math: str) -> str:
    math = _NEWLINE_COMMAND.sub(r"\\n", math)

    def text_to_roman(m: re.Match) -> str:  # \text{} is text mode, where ^ and _ are errors; \mathrm{} allows them
        inner = m.group(1)
        return m.group(0) if not re.search(r"\^|(?<!\\)_", inner) else "\\mathrm{" + inner.replace(" ", "\\ ") + "}"

    return _TEXT_WITH_SCRIPT.sub(text_to_roman, math)


def _wrap_bare(text: str) -> str:
    """Puts \\( \\) around formula pieces written with no delimiters, e.g. 250\\times240 or Cu^{2+}."""

    def wrap(m: re.Match) -> str:
        token = m.group(0)
        if not _IS_MATH.search(token) or "://" in token:
            return token
        core = token.rstrip(".,;:")
        tail = token[len(core):]
        head = ""
        while core and core[0] == "(" and core.count("(") > core.count(")"):
            head, core = head + "(", core[1:]
        while core and core[-1] == ")" and core.count(")") > core.count("("):
            core, tail = core[:-1], ")" + tail
        return f"{head}\\({_fix_formula(core)}\\){tail}" if core else token

    return _TOKEN.sub(wrap, text)


def clean_latex_text(text: str) -> str:
    for pattern, command in _CONTROL_FIXES:
        text = pattern.sub(command, text)
    text = _DOUBLE_ESCAPED_NEWLINE.sub("\n", text)
    out, last = [], 0

    def plain(part: str) -> str:
        part = _PLAIN_ESCAPED_NEWLINE.sub("\n", part)
        part = _LINE_END_BACKSLASH.sub("", part)
        return _wrap_bare(part)

    text = _MISMATCHED.sub(lambda m: f"\\({m.group(1)}\\)" if m.group(1) is not None else f"\\[{m.group(2)}\\]", text)
    # a formula that was opened and never closed is closed at the end of its line
    text = _UNCLOSED_INLINE.sub(lambda m: f"\\({m.group(1)}\\){m.group(2)}", text)
    for m in _MATH.finditer(text):
        out += [plain(text[last:m.start()]), _fix_formula(m.group(0))]
        last = m.end()
    out.append(plain(text[last:]))
    return "".join(out)

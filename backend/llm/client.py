"""
Thin adapter so agents/research_agent.py, agents/verification_agent.py,
and agents/relevance_checker.py can keep calling
`.chat(messages=[{"role": "user", "content": ...}])` and reading
`response["choices"][0]["message"]["content"]` exactly as they did
against IBM WatsonX's ModelInference — only the provider underneath
changes. Backed by Groq (fast inference, generous free tier) via
LangChain's ChatGroq.

Get a free API key at console.groq.com and set GROQ_API_KEY.
"""

import json
import re

from config.settings import settings
from langchain_groq import ChatGroq
from llm.retry import invoke_with_retry

# An LLM sometimes writes informal notation inside a JSON string value - e.g. "A\B" for set difference, or
# a LaTeX command like "\," (thin space) it forgot to double-escape - a literal backslash not followed by
# one of JSON's own escape characters, which json.loads rejects outright ("Invalid \escape") even though
# the rest of the object is well-formed. Confirmed for real: notes/store.py's UNIT_PROMPT reply for
# "Further on Sets" failed to parse on roughly half of a series of otherwise-identical calls, always at
# exactly this kind of stray backslash, never at a structural problem.
#
# Matches ONE token at a time - either an already-valid "\\" pair (left alone) or a single backslash not
# followed by a real JSON escape char (doubled into one). The two alternatives matter: a naive "double
# every backslash not immediately followed by a valid escape char" (the previous version of this fix) ran
# the regex at one backslash position at a time with no memory that a PRECEDING backslash already paired
# with it - so a genuinely valid "\\(" (an escaped backslash, then a bare paren) got its second backslash
# doubled too, turning correct JSON into broken JSON. Confirmed for real: notes/store.py's new
# CALC_UNIT_PROMPT asks for \( \)/\[ \] LaTeX delimiters, which are exactly this shape and never appeared
# densely enough in any earlier prompt's output to expose the bug until now. Matching "\\" as one 2-char
# token first, via alternation, means the regex engine consumes both characters together and never
# re-examines the second backslash on its own.
_ESCAPE_TOKEN = re.compile(r'\\\\|\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})')


# The same slip with a command whose first letter IS a JSON escape character parses without any error and silently
# loses the backslash: "\frac" becomes a form feed and "rac", "\times" a tab and "imes" (found in a saved study note).
# Only whole LaTeX command names are repaired. \neq, \ne and \nu are left out on purpose: these replies also carry
# Python code, where "\nu = 20" or "\neq = ..." is a new line that assigns a variable.
_LATEX_AS_ESCAPE = re.compile(
    r"\\\\|\\(?=(?:frac|forall|beta|bar|binom|boxed|begin|big[lr]?|bullet|boldsymbol|times|text|theta|tan|tanh|tau|tfrac|to|"
    r"triangle|therefore|tilde|top|rho|right|rightarrow|rangle|nabla|notin|nexists)(?![a-zA-Z]))"
)


def _fix_latex_escapes(text: str) -> str:
    return _LATEX_AS_ESCAPE.sub(r"\\\\", text)  # an already doubled pair stays as it is


def _fix_invalid_escapes(text: str) -> str:
    def repl(m: re.Match) -> str:
        tok = m.group(0)
        return tok if tok == "\\\\" else "\\" + tok  # already-valid pair: leave it; lone bad backslash: double it

    return _ESCAPE_TOKEN.sub(repl, text)


def parse_json_object(raw: str) -> dict | None:
    """The {...} object in an LLM's raw text reply, tolerating any stray prose/markdown fencing around
    it - None if there's no parseable JSON object at all. Shared by every caller that asks an LLM for a
    structured JSON response (exams/store.py's solve/elaborate prompts, notes/store.py's study notes)."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    candidate = _fix_latex_escapes(raw[start : end + 1])
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        try:
            data = json.loads(_fix_invalid_escapes(candidate))
        except json.JSONDecodeError:
            return None
    return data if isinstance(data, dict) else None


class LLMClient:
    def __init__(
        self,
        model_id: str | None = None,
        temperature: float = 0,
        max_tokens: int = 1500,
        reasoning_effort: str = "low",
        retry_attempts: int = 5,
        retry_max_wait: float = 30.0,
    ):
        # retry_attempts/retry_max_wait: invoke_with_retry's own defaults are right for a call whose
        # result the user is actually waiting on (an answer, an elaboration) - rate-limit backoff
        # capped at 30s per try, up to 5 tries, can legitimately add up to ~2 minutes before giving up.
        # A caller whose result is purely cosmetic (e.g. studyplan/coach.py's rationale text, already
        # designed to degrade to "no rationale" on ANY failure) should pass a much smaller budget here
        # instead - the whole point of that degrade-gracefully design is defeated if getting TO the
        # failure still costs minutes of retrying first.
        self.retry_attempts = retry_attempts
        self.retry_max_wait = retry_max_wait
        self.model = ChatGroq(
            model=model_id or settings.GROQ_MODEL,
            api_key=settings.GROQ_API_KEY,
            temperature=temperature,
            max_tokens=max_tokens,
            # openai/gpt-oss-120b (the current GROQ_MODEL default) is a
            # reasoning model: part of max_tokens gets spent on hidden
            # reasoning before the visible answer, and at Groq's default
            # ("medium") effort a small max_tokens can be consumed
            # entirely by that, returning empty content with
            # finish_reason="length". "low" leaves more of the budget for
            # the actual answer on these simple classification/extraction
            # tasks. Only openai/gpt-oss-20b, openai/gpt-oss-120b, and the
            # qwen3.x reasoning models on Groq accept this param — if
            # GROQ_MODEL is later pointed at a non-reasoning model, check
            # whether it still accepts reasoning_effort before assuming
            # this line is harmless.
            reasoning_effort=reasoning_effort,
        )

    def chat(self, messages: list[dict]) -> dict:
        """Same request/response shape the agents already use — a list
        of {"role", "content"} messages in, a WatsonX-style
        {"choices": [{"message": {"content": ...}}]} dict out — so the
        three call sites needed zero changes beyond how this object is
        constructed.
        """
        response = invoke_with_retry(
            self.model, messages, attempts=self.retry_attempts, max_wait=self.retry_max_wait
        )
        return {"choices": [{"message": {"content": response.content}}]}

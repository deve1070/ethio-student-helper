"""Unit test of agents/verification_agent.py: a claim in the textbook part of an answer (before "Explained
further") that the retrieved chunks do not support fails the check, while extra detail in the "Explained
further" part does not. Also checks that the workflow's retry feedback tells the drafting model to move such
a claim. A fake model returns fixed verifier replies; no network.
Run from backend/:   python test/test_verification_agent.py"""

import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.documents import Document

from agents.verification_agent import VerificationAgent

failures = 0


def check(name, cond):
    global failures
    if not cond:
        failures += 1
        print("FAIL:", name)


class FakeModel:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def chat(self, messages):
        self.prompts.append(messages[0]["content"])
        return {"choices": [{"message": {"content": self.reply}}]}


def run(reply: dict | str, mode: str = "explain"):
    agent = VerificationAgent.__new__(VerificationAgent)  # skip __init__: no Gemini client
    agent.model = FakeModel(reply if isinstance(reply, str) else json.dumps(reply))
    docs = [Document(page_content="An ion is an atom that has gained or lost electrons.")]
    return agent.check("An ion is a charged atom.", docs, question="What is an ion?", mode=mode), agent.model.prompts[0]


ok = {"contradictions": [], "incorrect_claims": [], "unsupported_claims": [], "relevant": True, "notes": "fine"}
r, prompt = run(ok)
check("clean answer passes", r["status"] == "PASS" and r["unsupported_claims"] == [])
check("prompt asks for textbook support of the first part", "unsupported_claims" in prompt and "Explained further" in prompt)

r, _ = run({**ok, "unsupported_claims": ["Ions conduct electricity in water"]})
check("unsupported textbook-part claim fails", r["status"] == "FAIL" and r["unsupported_claims"] == ["Ions conduct electricity in water"])
check("report lists it", "Not In Textbook: Ions conduct electricity in water" in r["verification_report"])

r, _ = run({k: v for k, v in ok.items() if k != "unsupported_claims"})
check("reply without the field is read as none", r["status"] == "PASS" and r["unsupported_claims"] == [])

r, _ = run("not json")
check("unparseable reply is ERROR with an empty list", r["status"] == "ERROR" and r["unsupported_claims"] == [])

# ---- tutor mode: giving the student's own final answer fails; the flag means nothing in explain mode
r, prompt = run({**ok, "gives_final_answer": True}, mode="tutor")
check("tutor: final answer given fails", r["status"] == "FAIL" and r["gives_final_answer"] is True)
check("tutor: prompt explains the rule", "without solving it" in prompt)
r, _ = run({**ok, "gives_final_answer": False}, mode="tutor")
check("tutor: method only passes", r["status"] == "PASS")
r, prompt = run({**ok, "gives_final_answer": True})
check("explain: flag ignored", r["status"] == "PASS" and r["gives_final_answer"] is False and "without solving it" not in prompt)

from agents.research_agent import ResearchAgent  # noqa: E402

p = ResearchAgent.generate_prompt(ResearchAgent.__new__(ResearchAgent), "Solve 2x = 6", "ctx", None, "tutor")
check("tutor draft prompt forbids the final result", "Do NOT solve the student's question" in p and "similar worked example" in p)
p = ResearchAgent.generate_prompt(ResearchAgent.__new__(ResearchAgent), "What is an ion?", "ctx", None)
check("explain draft prompt unchanged", "Do NOT solve" not in p)

# ---- the workflow turns unsupported claims into retry feedback and, on the last attempt, a note
from agents import workflow as W  # noqa: E402

wf = W.AgentWorkflow.__new__(W.AgentWorkflow)
wf.verifier = SimpleNamespace(check=lambda a, d, question=None, mode="explain": {
    "verification_report": "", "status": "FAIL", "incorrect_claims": [], "contradictions": [],
    "unsupported_claims": ["Ions conduct electricity in water"]})
state = {"draft_answer": "An ion is ...", "documents": [], "question": "What is an ion?", "research_attempts": 1}
u = wf._verification_step(state)
check("retry feedback asks to move the claim",
      'may only appear under "Explained further": Ions conduct electricity in water' in u["verification_feedback"])
wf.verifier = SimpleNamespace(check=lambda a, d, question=None, mode="explain": {
    "verification_report": "", "status": "FAIL", "incorrect_claims": [], "contradictions": [],
    "unsupported_claims": ["Ions conduct electricity in water"], "gives_final_answer": mode == "tutor"})
u = wf._verification_step({**state, "mode": "tutor"})
check("tutor retry feedback asks to remove the final answer", "gives the final answer" in u["verification_feedback"])
u = wf._verification_step({**state, "research_attempts": W.MAX_RESEARCH_ATTEMPTS})
check("last attempt note names it", "Not found in your textbook excerpts: Ions conduct electricity in water" in u["draft_answer"])

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)

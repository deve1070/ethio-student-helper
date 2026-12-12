"""Unit test of exams/cache.py's ExamCache.find_cached_answer: a cached answer is served only when the
cached question is close enough AND has the same numbers in the same order. A fake vector store returns
fixed (doc, distance) hits and a fake session returns the cached rows, so no database or embedding model
is involved. Run from backend/:   python test/test_exam_cache.py"""

import os
import sys
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exams.cache import CACHE_DISTANCE_THRESHOLD, ExamCache, question_numbers

failures = 0


def check(name, cond):
    global failures
    if not cond:
        failures += 1
        print("FAIL:", name)


# ---- number extraction
check("order kept", question_numbers("l1: 3x+2y=3, l2: 2x+3y=1") == [Decimal(n) for n in "1 3 2 3 2 2 3 1".split()])
check("equal values", question_numbers("2.50 kg and 07 s") == question_numbers("2.5 kg and 7 s"))
check("superscript digits", question_numbers("f(x) = x³") == [Decimal(3)])
check("none", question_numbers("Which gas is inert?") == [])


# ---- find_cached_answer
def cached(text):
    q = SimpleNamespace(id=uuid.uuid4(), question_text=text,
                        answers=[SimpleNamespace(answer_text=f"answer to: {text}", created_at=datetime(2026, 1, 1))])
    return q


class FakeStore:
    def __init__(self, hits):
        self.hits = hits  # [(question, distance)], nearest first, as PGVector returns them
        self.k = None

    def similarity_search_with_score(self, text, k, filter):
        self.k = k
        return [(SimpleNamespace(metadata={"exam_question_id": str(q.id)}), d) for q, d in self.hits][:k]


class FakeDB:
    def __init__(self, questions):
        self.by_id = {q.id: q for q in questions}

    def get(self, model, qid):
        return self.by_id.get(qid)


def lookup(text, hits):
    cache = ExamCache.__new__(ExamCache)  # skip __init__: no embedding model, no database
    cache.vector_store = FakeStore(hits)
    found = cache.find_cached_answer(FakeDB([q for q, _ in hits]), text, 12, "chemistry")
    return found, cache.vector_store.k


gas = cached("A gas has a volume of 100 L at 27 C and 750 torr. What is its volume at 200 torr?")
found, k = lookup(gas.question_text, [(gas, 0.0)])
check("identical question served", found is not None and found[0] is gas and k > 1)

found, _ = lookup("A gas has a volume of 101 L at 27 C and 750 torr. What is its volume at 200 torr?", [(gas, 0.009)])
check("one number changed: not served despite tiny distance", found is None)

found, _ = lookup("A gas has a volume of 100.0 L at 27 C and 750 torr. What is its volume at 200 torr?", [(gas, 0.01)])
check("same values written differently: served", found is not None)

lines_a = cached("Find the angle between l1: 3x+2y=3 and l2: 2x+3y=1")
found, _ = lookup("Find the angle between l1: 2x+3y=3 and l2: 3x+2y=1", [(lines_a, 0.004)])
check("same numbers, different order: not served", found is None)

near_wrong = cached("A gas has a volume of 100 L at 27 C and 760 torr. What is its volume at 200 torr?")
found, _ = lookup(gas.question_text, [(near_wrong, 0.002), (gas, 0.01)])
check("exact match found behind a closer near-duplicate", found is not None and found[0] is gas)

found, _ = lookup(gas.question_text, [(gas, CACHE_DISTANCE_THRESHOLD + 0.01)])
check("too far: not served even with equal numbers", found is None)

empty = cached(gas.question_text)
empty.answers = []
found, _ = lookup(gas.question_text, [(empty, 0.0), (gas, 0.0)])
check("question with no stored answer skipped", found is not None and found[0] is gas)

old = cached("What is the pH of 0.01 M HCl?")
old.answers = [SimpleNamespace(answer_text="old", created_at=datetime(2026, 1, 1)),
               SimpleNamespace(answer_text="new", created_at=datetime(2026, 1, 1) + timedelta(days=1))]
found, _ = lookup(old.question_text, [(old, 0.0)])
check("newest stored answer returned", found is not None and found[1].answer_text == "new")

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)

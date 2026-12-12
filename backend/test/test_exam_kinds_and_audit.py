"""Exam kinds (national / pilot / model), paper titles and folder names (exams/identity.py), finding a paper by kind,
national-only statistics, and the extraction checks (exams/audit.py) on the fault shapes found in December 2026.
Run from backend/:   python test/test_exam_kinds_and_audit.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from db.models import Base  # noqa: E402
from exams import audit as A  # noqa: E402
from exams import store as ST  # noqa: E402
from exams.identity import paper_dirname, paper_key, paper_title  # noqa: E402
from exams.models import EsslceAttempt, EsslcePaper, EsslcePassage, EsslceQuestion, EsslceTopicLink  # noqa: E402

# ---- titles and folder names
assert paper_title({"subject": "biology", "year_ec": 2016}) == "Biology National Exam 2016 E.C."
assert paper_title({"subject": "mathematics", "stream": "natural_science", "year_ec": 2015, "exam_kind": "model",
                    "provider": "aaeb"}) == "Mathematics (Natural Science) Model Exam 2015 E.C. (Addis Ababa Education Bureau)"
assert paper_title({"subject": "scholastic_aptitude_test", "year_ec": 2017, "exam_kind": "pilot", "provider": "eaes"}) \
    == "Scholastic Aptitude Test (SAT) Pilot Exam 2017 E.C."
assert paper_title({"subject": "physics", "year_ec": 2014, "round": "tikmt"}) == "Physics National Exam 2014 E.C. (Tikimt re-sit)"
assert paper_title({"subject": "english", "year_ec": 2016, "region": "tigray"}) == "English National Exam 2016 E.C. (Tigray sitting)"
assert paper_dirname({"subject": "biology", "year_ec": 2016}) == "biology_2016"  # existing national folders keep their names
assert paper_dirname({"subject": "biology", "year_ec": 2015, "exam_kind": "model", "provider": "aaeb"}) == "biology_2015_model_aaeb"
for bad in ({"exam_kind": "model"}, {"exam_kind": "national", "provider": "aaeb"}, {"exam_kind": "mock", "provider": "x"}):
    try:
        paper_key({"subject": "biology", "year_ec": 2015, **bad})
        raise AssertionError(f"accepted {bad}")
    except ValueError:
        pass

# ---- a model paper shares subject and year with the national paper; find_paper tells them apart
engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
Base.metadata.create_all(engine, tables=[EsslcePaper.__table__, EsslcePassage.__table__, EsslceQuestion.__table__,
                                         EsslceTopicLink.__table__, EsslceAttempt.__table__])
db = sessionmaker(bind=engine)()
national = EsslcePaper(subject="chemistry", year_ec=2015)
model = EsslcePaper(subject="chemistry", year_ec=2015, exam_kind="model", provider="aaeb")
db.add_all([national, model])
db.commit()
assert national.title == "Chemistry National Exam 2015 E.C."  # title filled from identity when not given
assert model.title == "Chemistry Model Exam 2015 E.C. (Addis Ababa Education Bureau)"
assert ST.find_paper(db, "chemistry", 2015) is national
assert ST.find_paper(db, "chemistry", 2015, exam_kind="model") is model
assert ST.find_paper(db, "chemistry", 2015, exam_kind="model", provider="aaeb") is model
try:
    ST.find_paper(db, "chemistry", 2015, exam_kind="pilot")
    raise AssertionError("found a pilot paper that does not exist")
except LookupError as e:
    assert "no pilot exam paper" in str(e)

# ---- national-only statistics: a unit's frequency and the readiness weights count national papers only
for paper, item in ((national, 1), (model, 1), (model, 2)):
    q = EsslceQuestion(paper_id=paper.id, item_no=item, stem=f"q{paper.id}-{item}", options=["a", "b", "c", "d"],
                       answer_index=0, answer_source="official_key", review_status="approved")
    db.add(q)
    db.flush()
    db.add(EsslceTopicLink(question_id=q.id, grade=11, unit="Unit 1: Acids", score=0.1, rank=1, verified=True))
db.commit()
assert ST.eligible_units(db, "chemistry") == [{"grade": 11, "unit": "Unit 1: Acids", "questions": 3}]  # practice: all
assert ST.eligible_units(db, "chemistry", ("national",)) == [{"grade": 11, "unit": "Unit 1: Acids", "questions": 1}]
stats = ST.unit_exam_stats(db, "chemistry", 11, "Unit 1: Acids")
assert stats["per_year"] == {2015: 1} and len(stats["question_ids"]) == 1 and stats["total_years"] == 1, stats
assert len(ST.unit_question_ids(db, "chemistry", 11, "Unit 1: Acids")) == 3  # unit practice draws from every kind


# ---- audit checks, each on the shape of a real fault
def item(n, stem, options=("a", "b", "c", "d"), section=None, passage=None, diagram=False):
    return {"n": n, "stem": stem, "options": list(options), "section": section, "passage": passage, "diagram": diagram}


def codes(findings):
    return [(n, code) for n, _lvl, code, _msg in findings]


DIALOGUE = "Directions: Items 19 - 44 are presented in the form of dialogue."
# 187 English items kept only the blank speaker line; complete dialogues (lowercase roles included) pass
assert codes(A.check_dialogue(item(30, "Shimelis: ______", section=DIALOGUE))) == [(30, "dialogue_incomplete")]
assert A.check_dialogue(item(30, "Police officer: Can you describe him?\nBystander: ______", section=DIALOGUE)) == []
assert A.check_dialogue(item(76, "Daniel: I got the job I told you about.\nyou: ______", section=DIALOGUE)) == []
assert A.check_dialogue(item(3, "The man ______ to the market yesterday.")) == []  # a gap-fill is not a dialogue

# the demographic heading (items 91-94) carried by the map questions 95-100
DEMOGRAPHIC = "QUESTIONS 91-94 ARE BASED ON THE DEMOGRAPHIC DATA OF A HYPOTHETICAL REGION"
assert codes(A.check_section_range(item(95, "x", section=DEMOGRAPHIC))) == [(95, "section_out_of_range")]
assert A.check_section_range(item(92, "x", section=DEMOGRAPHIC)) == []
assert A.heading_range("Section Two: Quantitative Reasoning (Questions 36 - 60)") == (36, 60)
assert A.heading_range("The war of 1935-1941 changed Ethiopia") is None  # years are not an item range

# option A held the end of the stem (English 2008 #111)
assert codes(A.check_options(item(111, "altogether, majority of the students surveyed reported. What is the",
                                  ("most likely research topic for the above study?", "Factors.", "The contribution.",
                                   "The relationship.")))) == [(111, "option_holds_stem")]
# sentence-correction items whose options are all questions are fine
assert A.check_options(item(27, "(Choose the correct sentence)", ("What are you doing?", "What you doing?",
                                                                    "What doing you?", "Doing what you?"))) == []
# a lost minus sign, and [?]
assert codes(A.check_options(item(6, "Torque for F = (2i [?] 3j + 4k) N?"))) == [(6, "unreadable_text")]
assert codes(A.check_options(item(6, "Find r x F", ("6i ? 6j + 12k", "b", "c", "d")))) == [(6, "unreadable_text")]
# two turns on one line are a full dialogue
assert A.check_dialogue({"n": 9, "stem": "Student: I came late because I missed the bus. Teacher: its strange. ______?",
                         "section": "SECTION SIX: Speaking"}) == []
# "the periodic table" is the general table every student knows, not a printed figure
assert codes(A.check_options(item(9, "Where is element X found in the periodic table?"))) == []
# a stem's own closing "?" next to option A's text is not a lost sign
assert codes(A.check_options(item(7, "What is the rate when [A] = 0.60 M ?", ("0.0033M/s", "0.04M/s", "c", "d")))) == []
assert codes(A.check_options(item(8, "Normality of 0.3 M Al2(SO4)3?", ("0.9", "1.8", "0.6", "0.9")))) == [(8, "identical_options")]
assert A.check_options(item(99, "She doesn't speak French, ______ ?")) == []  # a question tag is not a lost sign
# a figure referred to but neither transcribed nor marked; a function's graph and typed-in data are fine
assert codes(A.check_options(item(96, "What does the symbol on the map below indicate?"))) == [(96, "figure_not_transcribed")]
assert A.check_options(item(96, "What does the symbol on the map below indicate?", diagram=True)) == []
assert A.check_options(item(2, "Which is true about the graph of f(x) = (5/7)^x?")) == []
assert A.check_options(item(17, "The following data shows results: 74, 82, 70, 64, 58, 94, 76. Find Q3.")) == []
# the figure word as a modifier, a function named in the stem, and data typed after "as:" are not printed figures
for n, stem in enumerate(("Which of the following map projection is best suited for middle latitude regions?",
                          "The map projection types that produce circular maps is:",
                          "Which of the following sketch map used for finding ones way around a new place?",
                          "Which of the following is the standard deviation of the data given as: 4, 6, 8, 10, 12?",
                          "What is the equation of the line tangent to the curve f(x) = x^3 + 2x - 1 at x = -1?",
                          "Which one of the following is necessarily true about the graph f?",
                          "What is the slope of the curve y = 2x at x = 1?",
                          "Which one of the following is necessarily true about the graph $f$?",
                          r"Which is true about the graph \(f\)?",
                          "______ you see the dictionary on the table, bring it to me.",
                          "A cup of coffee at 80 C is placed on the table in a room."), start=1):
    assert A.check_options(item(n, stem)) == [], stem
# ...while real references are still caught
for stem in ("Use the following table to answer.", "Refer to the graph below.", "In the figure shown, find x.",
             "The following map shows the rivers. Which is the longest?", "In the circuit below, what is the current?"):
    assert codes(A.check_options(item(1, stem))) == [(1, "figure_not_transcribed")], stem
# options that carry their own letters, and the strip the re-read applies
assert codes(A.check_options(item(54, "Tangent line?", ("A. y = 5x + 1", "B. y = -5x - 1", "C. y = 5x + 9", "D. y = 5x - 1")))) == \
    [(54, "option_letter_in_text")]
assert A.check_options(item(3, "Pick one", ("A. Addis", "Bahir Dar", "Dire Dawa", "Hawassa"))) == []  # one is a name, not a pattern
assert [A.strip_own_letter(L, o) for L, o in zip("ABCD", ("A. y = 1", "B) 2", "C. 3", "A. 4"))] == ["y = 1", "2", "3", "A. 4"]

# options carried over from another item under a different heading
same = ("Mali", "Ghana", "Songhai", "Kanem")
assert sorted(codes(A.check_borrowed_options([item(1, "x", same, "Section A"), item(9, "y", same, "Section B")]))) == \
    [(1, "options_borrowed"), (9, "options_borrowed")]
assert A.check_borrowed_options([item(49, "x", same, "Compare P and Q"), item(50, "y", same, "Compare P and Q")]) == []

# passages: SAT 2017 items 15-18 linked to Passage I; an unlinked item; English 2014 passage missing paragraphs 1-2
P = {"P1": {"title": "Passage I (questions 11-14)", "text": "(1) a\n\n(2) b", "first_paragraph": 1},
     "P2": {"title": "Passage II (questions 15-18)", "text": "(1) c", "first_paragraph": 1}}
found = codes(A.check_passages([item(12, "x", passage="P1"), item(15, "x", passage="P1"), item(16, "x")], P))
assert found == [(15, "passage_mismatch"), (16, "passage_unlinked")], found
late = {"P1": {"title": "Passage", "text": "(3) c\n\n(4) d", "first_paragraph": 3}}
assert codes(A.check_passages([], late)) == [(None, "passage_starts_late")]
gap = {"P1": {"title": "Passage", "text": "(1) a\n\n(3) c", "first_paragraph": 1}}
assert codes(A.check_passages([], gap)) == [(None, "passage_paragraph_gap")]

# repeated text (a vision model repeating itself)
loop = "The cell membrane controls what enters and leaves the cell. " * 2
assert codes(A.check_options(item(5, loop))) == [(5, "repeated_text")]

# validate() reports the findings so question_flags attaches them to the item
from exams import tools  # noqa: E402

parsed = {"questions": [{"n": 1, "stem": "Shimelis: ______", "options": dict(zip("ABCD", "abcd")), "section": DIALOGUE,
                         "passage": None, "diagram": None, "printed_page": 1}], "passages": {}}
issues = tools.validate(parsed, expected=range(1, 2))
assert ("FAIL", "Q1: dialogue_incomplete: only one speaker turn (Shimelis) before the blank; the rest of the "
                "conversation is missing") in issues, issues
assert "dialogue_incomplete" in tools.question_flags(parsed, issues, [])[1][0]

# ---- a cover page with nothing to transcribe is a finished page, not a failed one
from exams.extract import transcribe_page  # noqa: E402
from exams.tools import parse_transcript  # noqa: E402

text, problem = transcribe_page(lambda jpg, note: "@no_questions", b"", 1, tries=1)
assert text == "@no_questions" and problem == ""
assert parse_transcript("@page 1\n@no_questions\n@page 2\nQ1 | Stem?\nA. a\nB. b\nC. c\nD. d\n")["questions"][0]["n"] == 1

# ---- resume: a second run on the same file only pays for the page that came back empty
import json  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

from PIL import Image  # noqa: E402

from exams.extract import run_extract  # noqa: E402

work = Path(tempfile.mkdtemp())
pdf = work / "paper.pdf"
Image.new("RGB", (400, 500), "white").save(pdf, save_all=True, append_images=[Image.new("RGB", (400, 500), "white")])
seen_pages = []
page2_down = [True]  # the vision call fails on page 2 for the whole first run


def flaky(jpg, note):
    seen_pages.append(note)
    if "page 2" in note and page2_down[0]:
        return ""
    return f"Q{1 if 'page 1' in note else 2} | Stem?\nA. a\nB. b\nC. c\nD. d"


meta = {"subject": "chemistry", "year_ec": 2016, "exam_kind": "model", "provider": "lideta"}
quiet = dict(expected=(1, 2), use_ocr=False, log=lambda *_: None, pause_seconds=0, retry_waits=(0,))
first = run_extract(pdf, work, meta, flaky, **quiet)
assert json.loads((first["dir"] / "paper.json").read_text())["failed_pages"] == [2]
page2_down[0] = False
before = len(seen_pages)
run_extract(pdf, work, meta, flaky, **quiet)
assert seen_pages[before:] == ["This is printed page 2 of the booklet."]  # page 1 was kept, not paid for again
assert json.loads((first["dir"] / "paper.json").read_text())["failed_pages"] == []

# ---- a number printed twice: the repeat between n and n+2 is item n+1
opts = "A. a\nB. b\nC. c\nD. d\n"
twice = parse_transcript(f"@page 15\nQ81 | One?\n{opts}Q81. | Two?\n{opts}Q83. | Three?\n{opts}")
assert [q["n"] for q in twice["questions"]] == [81, 82, 83] and twice["questions"][1]["stem"] == "Two?"
assert any("prints 81 twice" in p for p in twice["problems"])
same = parse_transcript(f"@page 1\nQ5 | One?\n{opts}Q5 | Two?\n{opts}Q6 | Three?\n{opts}")  # no gap: left for review
assert [q["n"] for q in same["questions"]] == [5, 5, 6]

# ---- " | " inside a stem: a line break before a speaker turn or a lettered sentence, left alone in a table
from exams.tools import stem_lines  # noqa: E402

assert stem_lines("Abel: Which way? | Bonsa: By underground. | Abel: Shortest? | Bonsa: ______") == \
    "Abel: Which way?\nBonsa: By underground.\nAbel: Shortest?\nBonsa: ______"
assert stem_lines("a. They called it a holiday. | b. Few people heard. | c. But then") == \
    "a. They called it a holiday.\nb. Few people heard.\nc. But then"
for unchanged in ("Source of income | P | Q | R", "Consider the following table. | DIAGRAM: Table with two columns"):
    assert stem_lines(unchanged) == unchanged
dialogue = parse_transcript("@page 1\nQ98 | Abel: Which way? | Bonsa: ______\nA. a\nB. b\nC. c\nD. d\n")
assert dialogue["questions"][0]["stem"] == "Abel: Which way?\nBonsa: ______"

# ---- a table inside a question: one "|" line per row under the Q line; a run-together table is a fault
from exams.extract import split_markup  # noqa: E402

table_md = ("@page 6\nQ36 | For 2A + B -> 2C the following data were obtained. What is the rate law?\n"
            "| Experiment | [A] | [B] | Rate |\n| 1 | 0.5 | 0.5 | 10 |\n| 2 | 0.5 | 1.0 | 20 |\n"
            "A. Rate=K[A]^2[B]\nB. Rate=K[A]^2\nC. Rate=K[A][B]\nD. Rate=K[B]\n")
assert split_markup(table_md)[1] == []  # row lines are kept, not dropped as commentary
tq = parse_transcript(table_md)["questions"][0]
assert tq["stem"].splitlines()[1:] == ["| Experiment | [A] | [B] | Rate |", "| 1 | 0.5 | 0.5 | 10 |", "| 2 | 0.5 | 1.0 | 20 |"]
assert len(tq["options"]) == 4 and codes(A.check_options(item(36, tq["stem"]))) == []
flat = "Data: | Experiment | [A] | [B] | Rate | 1 | 0.5 | 0.5 | 10 | 2 | 0.5 | 1.0 | 20 What is the rate law?"
assert codes(A.check_options(item(36, flat))) == [(36, "table_flattened")]

# ---- a ranged heading covers only its printed items; the broader heading applies again after it
from exams.tools import scope_sections  # noqa: E402

S2, H = "Section Two: Quantitative Reasoning (Questions 36 - 60)", "For Questions 53 - 55, use the following information"
carried = [(52, S2), (53, H), (54, H), (55, H), (56, H), (57, H), (60, S2)]
assert scope_sections(carried) == [S2, H, H, H, S2, S2, S2]
assert scope_sections([(90, "QUESTIONS 91-94 ARE BASED ON THE TABLE"), (91, "QUESTIONS 91-94 ARE BASED ON THE TABLE"),
                       (95, "QUESTIONS 91-94 ARE BASED ON THE TABLE")]) == [None, "QUESTIONS 91-94 ARE BASED ON THE TABLE", None]
assert scope_sections([(1, "Choose the best answer."), (2, None), (3, "Choose the best answer.")]) == \
    ["Choose the best answer.", None, "Choose the best answer."]  # a heading without a range, or none, is left as it is
# a ranged heading transcribed only on a later item still covers the earlier items in its range
DEMO, MAP = "QUESTIONS 91-94 ARE BASED ON THE DEMOGRAPHIC DATA", "QUESTIONS 95-100 ARE BASED ON THE ATTACHED MAP"
assert scope_sections([(94, DEMO), (95, DEMO), (96, DEMO), (97, MAP), (98, DEMO), (101, DEMO)]) == \
    [DEMO, MAP, MAP, MAP, MAP, None]
# a heading without a printed range is never used as the fallback
assert scope_sections([(48, "Section Five: Reasoning"), (49, "Questions 49 and 50 use the chart"),
                       (51, "Questions 51 - 55 use the table"), (56, "Questions 51 - 55 use the table")]) == \
    ["Section Five: Reasoning", "Questions 49 and 50 use the chart", "Questions 51 - 55 use the table", None]
headed = parse_transcript("@page 1\n@section Questions 1-2 use the table\nQ1 | a?\nA. a\nB. b\nC. c\nD. d\n"
                          "Q2 | b?\nA. a\nB. b\nC. c\nD. d\nQ3 | c?\nA. a\nB. b\nC. c\nD. d\n")
assert [q["section"] for q in headed["questions"]] == ["Questions 1-2 use the table"] * 2 + [None]

# ---- reread: a flagged item and a passage missing its opening paragraphs are re-read from the photos
import json  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

from PIL import Image  # noqa: E402

from exams import reread as RR  # noqa: E402

folder = Path(tempfile.mkdtemp())
DIALOGUE_1 = "Directions: Items 1 - 20 are presented in the form of dialogue."
for pg in (1, 2):
    Image.new("RGB", (60, 80), "white").save(folder / f"p{pg:02d}.jpg")
recs = [
    {"item_no": 1, "part": None, "section": DIALOGUE_1, "stem": "Shimelis: ______", "underlined": [],
     "options": ["a", "b", "c", "d"], "passage_key": None, "printed_page": 1, "has_diagram": False,
     "diagram_note": None, "flags": ["dialogue_incomplete: only one speaker turn"]},
    {"item_no": 2, "part": None, "section": None, "stem": "Fine question?", "underlined": [],
     "options": ["e", "f", "g", "h"], "passage_key": "P1", "printed_page": 2, "has_diagram": False,
     "diagram_note": None, "flags": []},
]
(folder / "questions.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
(folder / "passages.json").write_text(json.dumps({"P1": {"id": "P1", "title": "Passage I", "pages": [2],
                                                         "paragraphs": [{"n": 3, "text": "Third."}]}}))
notes = []


def item_call(jpg, note):
    notes.append(note)
    assert jpg[:2] == b"\xff\xd8"  # a JPEG of the pages
    return json.dumps({"item_no": 1, "stem": "Abebe: Where were you?\nShimelis: ______", "options": ["a", "b", "c", "d"],
                       "section": DIALOGUE_1, "passage_title": None, "table": None, "has_diagram": False, "diagram_note": None})


def passage_call(jpg, note):
    return json.dumps({"title": "Passage I", "paragraphs": [{"n": 1, "text": "First."}, {"n": 2, "text": "Second."},
                                                            {"n": 3, "text": "Third."}]})


out = RR.run_reread(folder, item_call, passage_call, json.loads, log=lambda *_: None, pause_seconds=0)
assert sorted(out["changed"]) == ["item 1", "passage P1"] and out["remaining"] == [], out
assert "dialogue_incomplete" in notes[0] and "Stored transcription" in notes[0]
fixed = [json.loads(l) for l in (folder / "questions.jsonl").read_text().splitlines()]
assert fixed[0]["stem"].startswith("Abebe:") and fixed[0]["flags"] == [] and fixed[1] == recs[1]
assert [p["n"] for p in json.loads((folder / "passages.json").read_text())["P1"]["paragraphs"]] == [1, 2, 3]
log = [json.loads(l) for l in (folder / "reread_log.jsonl").read_text().splitlines()]
assert {e.get("item_no") or e.get("passage") for e in log} == {1, "P1"}  # the replaced records are kept
assert RR.run_reread(folder, item_call, passage_call, json.loads, log=lambda *_: None, pause_seconds=0)["changed"] == []

# a fault the re-read could not clear (the photo really shows two identical options) stays on the record
recs[1]["options"] = ["e", "e", "g", "h"]
(folder / "questions.jsonl").write_text("\n".join(json.dumps(r) for r in [fixed[0], recs[1]]))
same = lambda jpg, note: json.dumps({"item_no": 2, "stem": "Fine question?", "options": ["e", "e", "g", "h"],  # noqa: E731
                                     "section": None, "passage_title": "Passage I", "table": None,
                                     "has_diagram": False, "diagram_note": None})
RR.run_reread(folder, same, passage_call, json.loads, log=lambda *_: None, pause_seconds=0)
kept = [json.loads(l) for l in (folder / "questions.jsonl").read_text().splitlines()][1]
assert [f.split(":")[0] for f in kept["flags"]] == ["identical_options"], kept["flags"]

# a fault confirmed against the photo is not re-read again and keeps its confirmation
from exams.audit import text_faults  # noqa: E402

confirmed = dict(kept, flags=kept["flags"] + ["photo_checked: identical_options"])
(folder / "questions.jsonl").write_text("\n".join(json.dumps(r) for r in [fixed[0], confirmed]))
RR.run_reread(folder, lambda *_: (_ for _ in ()).throw(AssertionError("re-read a checked item")), passage_call,
              json.loads, log=lambda *_: None, pause_seconds=0)
after = [json.loads(l) for l in (folder / "questions.jsonl").read_text().splitlines()][1]
assert "photo_checked: identical_options" in after["flags"] and not text_faults(after["flags"])

# options that repeat their own letters are repaired without any model call
lettered = dict(kept, options=["A. N and M", "B. A and B", "C. Q and R", "D. A and D"], flags=[])
(folder / "questions.jsonl").write_text("\n".join(json.dumps(r) for r in [fixed[0], lettered]))


def no_call(*_):
    raise AssertionError("no model call is needed")


out = RR.run_reread(folder, no_call, no_call, json.loads, log=lambda *_: None, pause_seconds=0)
repaired = [json.loads(l) for l in (folder / "questions.jsonl").read_text().splitlines()][1]
assert repaired["options"] == ["N and M", "A and B", "Q and R", "A and D"] and "item 2" in out["changed"]
assert repaired["flags"] == [] and json.loads((folder / "reread_log.jsonl").read_text().splitlines()[-1])["item_no"] == 2
lines = dict(repaired, stem="Abel: Which way? | Bonsa: ______")
(folder / "questions.jsonl").write_text("\n".join(json.dumps(r) for r in [fixed[0], lines]))
RR.run_reread(folder, no_call, no_call, json.loads, log=lambda *_: None, pause_seconds=0)
assert [json.loads(l) for l in (folder / "questions.jsonl").read_text().splitlines()][1]["stem"] == "Abel: Which way?\nBonsa: ______"

# ---- publisher keys: stored as publisher_key, never approved in bulk, served only when both solvers reach the key
from types import SimpleNamespace  # noqa: E402

pilot = EsslcePaper(subject="chemistry", year_ec=2016, exam_kind="pilot", provider="eaes", form="016")
db.add(pilot)
db.commit()
assert pilot.title == "Chemistry Pilot Exam 2016 E.C. (booklet 016)" and paper_dirname(
    {"subject": "chemistry", "year_ec": 2016, "exam_kind": "pilot", "provider": "eaes", "form": "016"}) == "chemistry_2016_pilot_eaes_016"
for item in (1, 2):
    db.add(EsslceQuestion(paper_id=pilot.id, item_no=item, stem=f"p{item}", options=["a", "b", "c", "d"], review_status="needs_key"))
db.commit()
db.refresh(pilot)
ST.attach_key(db, pilot, {1: "B", 2: "C"}, log=lambda *_: None)
assert {q.answer_source for q in pilot.questions} == {"publisher_key"}
assert ST.approve(db, pilot, all_clean=True) == 0 and ST.approve(db, pilot, items={2}, who="teacher") == 1
assert ST.attach_key(db, national, {1: "A"}, log=lambda *_: None)["attached"] == 1 and national.questions[0].answer_source == "official_key"

pq = SimpleNamespace(item_no=1, answer_index=1, answer_source="publisher_key", review_status="needs_review",
                     flags=[], explanation=None, supporting_quote=None, verification_code=None,
                     verification_output=None, cross_check_status=None, cross_check_secondary_answer=None,
                     reviewed_by=None, reviewed_at=None, printed_issue=None)
assert ST._check_publisher_key(pq, {"resolved": True, "agreement": True, "answer_index": 1, "explanation": "why"})
assert pq.review_status == "approved" and pq.answer_index == 1 and pq.explanation == "why"
assert not ST._check_publisher_key(pq, {"resolved": True, "agreement": True, "answer_index": 2, "explanation": "x"})
assert pq.review_status == "needs_review" and pq.answer_index == 1 and pq.cross_check_secondary_answer == 2
assert not ST._check_publisher_key(pq, {"resolved": True, "agreement": False, "answer_index": 1, "explanation": "x"})
# both solvers confirm the key, but the stem refers to a graph nobody transcribed: confirmed, still held for a person
pq.flags = ["figure_not_transcribed: refers to 'the graph' but no table or figure is transcribed or marked"]
assert ST._check_publisher_key(pq, {"resolved": True, "agreement": True, "answer_index": 1, "explanation": "why"})
assert pq.review_status == "needs_review" and pq.cross_check_status == "agreed"
from exams.audit import text_faults  # noqa: E402

assert text_faults(["needs_figure", "an empty option", "identical_options: x"]) == ["an empty option", "identical_options: x"]
assert text_faults(["identical_options: x", "photo_checked: identical_options"]) == []
assert text_faults(["identical_options: x", "photo_checked: dialogue_incomplete"]) == ["identical_options: x"]

# ---- a figure printed on another page: the photo served is figure_page's, else the question's own page
fq = SimpleNamespace(paper=SimpleNamespace(source_dir="exams_out/geography_2016"), printed_page=21, figure_page=20)
assert ST._diagram_photo_path(fq) == "exams_out/geography_2016/p20.jpg"
fq.figure_page = None
assert ST._diagram_photo_path(fq) == "exams_out/geography_2016/p21.jpg"

# ---- a stored paper's audit leaves out a fault someone compared with the photo and found printed that way
from exams.audit import audit_paper  # noqa: E402


def _stored(flags):
    q = SimpleNamespace(item_no=1, stem="Which is right?", options=["same", "same", "other", "last"], section=None,
                        passage_id=None, has_diagram=False, flags=flags)
    return SimpleNamespace(questions=[q], passages=[])


assert [f[2] for f in audit_paper(_stored(None))] == ["identical_options"]
assert audit_paper(_stored(["photo_checked: identical_options"])) == []
assert [f[2] for f in audit_paper(_stored(["photo_checked: unreadable_text"]))] == ["identical_options"]

print("EXAM KINDS AND AUDIT TESTS PASSED")

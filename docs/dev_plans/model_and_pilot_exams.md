# Model and pilot exams: storage, extraction with built-in checks, solving, and serving

Status: proposed 2026-12-11, waiting for approval.

## Goal

Load the 92 model and pilot exam files in `backend/exams/content/model/` and `backend/exams/content/pilot _exam/` into the
exam bank. Each paper gets a descriptive name and every question gets an answer that two independent solvers agree on.
The extraction pipeline itself learns the checks we have been doing by hand this month, so these papers (and any future
national paper) come out with complete dialogues, correctly linked passages and correct section headings the first time.

## Decisions already made (2026-12-11)

| Question | Decision |
|---|---|
| Publisher answer sheets (AAEB, "with solution" booklets) | Stored as a new answer source `publisher_key`; always checked by two independent solvers; any disagreement goes to the user before the question is served. Never called official. |
| Where students find them | Separate lists: "Past national exams", "Pilot exams", "Model exams". Each paper has a descriptive title. |
| Which features use them | Mock exams and practice, daily challenge, diagnostic, spaced review, per-unit practice. NOT the "how often this unit appears in the national exam" statistics, and NOT "this question is from the national exam" lookups. |
| Duplicate files | One booklet per exam. Exact duplicates are skipped; shuffled booklets of one exam load the clearest copy and record the other booklet codes. Two files that turn out to be different exams are both loaded. |

## What is in the folders (inventory 2026-12-11)

- `model/`: 62 PDFs and 1 HTML page. Publishers: Addis Ababa Education Bureau (AAEB, 2015–2016 E.C.), Dessie, Arada
  sub-city (2017), MASS ("Regular Class"), Qesem boarding schools (1st round), Entrance Tricks online models (2016) and a few
  unlabelled 2017–2018 models. Answer sheets exist only for AAEB Maths, English and SAT.
- `pilot _exam/`: 29 PDFs: EAES pilot exams 2016 and 2017 for Biology, Chemistry, English, Maths, Physics, SAT,
  Geography and History. Physics booklet 011 and English code 005 include answers. About 20 files are scans with no
  text layer, so extraction must go through the vision model.
- Exact duplicates found by SHA-256: the Arada 2017 Biology, English, Maths (natural science), Physics and SAT models each
  also appear under a second file name (5 pairs). Probable same-exam booklets: Chemistry pilot 2016 (5 files), SAT pilot 2017
  booklets 074, 075, 076 (2 files) and 077, English pilot 2016 (2 files).

## Part 1: storage

### Chosen: extend `esslce_papers` with the kind of exam and who published it

`EsslcePaper` gains:

| Column | Meaning |
|---|---|
| `exam_kind` | `national` (the EAES ESSLCE sitting), `pilot` (the EAES pilot/trial exam before the national sitting) or `model` (a mock set by a bureau or school). Not null, default `national`, so every existing paper keeps its meaning. |
| `provider` | Short code of the publisher: `""` for EAES national, `eaes` for pilots, `aaeb`, `oromia_eb`, `arada`, `lideta`, `dessie`, `haramaya`, `mass`, `entrance_tricks` (from each cover page; the full list is `exams.identity.PROVIDERS`) |
| `title` | The descriptive name shown to students, e.g. "Biology Model Exam 2015 E.C. (Addis Ababa Education Bureau)". Filled for every paper, national ones included ("Biology National Exam 2016 E.C."), so every caller shows `paper.title` instead of building "ESSLCE {year} E.C." itself. |
| `sibling_booklets` | Booklet codes of the other copies of the same exam that were not loaded (JSON list). |

The unique constraint `uq_exam_paper` becomes (subject, stream, year_ec, exam_kind, provider, round, region,
delivery_mode). `answer_source` gains the value `publisher_key`.

Migration: add the four columns with server defaults, backfill `title` for existing papers, replace the unique
constraint. Nothing is dropped and no row is deleted.

Every caller that identifies a paper is migrated in the same change, with no fallback path:
`store.find_paper`, `extract.paper_dirname`, `cli._paper_args` (new `--kind`, `--provider`), `routes_esslce` (paper
lists, cover, question payloads), `routes_channel`, `routes_progress`, `bank_lookup`, `telegram_bot/inline_quiz.py`,
`evaluation/`, the loader scripts and `status_rows`.

### Alternatives considered

| Option | For | Against |
|---|---|---|
| **Extend `esslce_papers` (chosen)** | One pipeline, one set of features; every fix to extraction, grading, explanations and the printed-issue notes applies to all exams at once. | Table names still say "esslce" although pilots/models are not the ESSLCE; documented in the model. |
| Separate `model_papers` / `model_questions` tables | Clean separation. | Duplicates ~2,000 lines of pipeline and every student feature; fixes would have to be made twice. Against "fix shared infrastructure". |
| Encode the kind in `round` (e.g. `round="aaeb_model"`) | No migration. | Hides two facts in one free-text field; every feature that must tell national from model would parse strings. |
| Rename tables to `exam_*` | Accurate names. | Collides with the existing `exam_questions` (solver cache); large migration on production for naming only. |

## Part 2: file naming and intake

Files are renamed in place to the existing convention, extended with the kind and provider:

    content/model/<subject>/<subject>_<ec>_<provider>_model[_<round>][_<stream>].pdf
    content/pilot/<subject>/<subject>_<ec>_eaes_pilot_booklet<code>.pdf

e.g. `content/model/biology/biology_2015_aaeb_model.pdf`, `content/pilot/sat/sat_2017_eaes_pilot_booklet076.pdf`.
An answer sheet sits next to its exam as `<same name>_answers.pdf`. `content/intake_manifest.json` records, per file:
original file name, SHA-256, new name, kind, provider, subject, stream, year, booklet code, duplicate-of, and why a file
was skipped. Year and provider that cannot be read from the file name are read from the cover page; anything still
unknown is listed for the user rather than guessed.

## Part 3: extraction with the checks built in

Today the vision transcript is loaded as is, and the faults are found later, one class at a time, by hand. Each fault
class we fixed this month becomes an automatic check in a new module `exams/audit.py`, run by `extract` and refused or
flagged by `load`:

| Fault found this month | Automatic check |
|---|---|
| Dialogue questions saved with only the blank speaker line (187 English items) | A question under a dialogue heading, or whose stem has a speaker label and a blank, must contain at least one other speaker turn. |
| Passage missing paragraphs, stray sentence from another passage, passage never extracted, questions 15–18 linked to Passage I | Headings like "Questions 11–14 are based on Passage I" are parsed into item ranges; each item in a range must link to that passage, every range must have a passage, and a passage's text must lie on the pages between its heading and its first question. |
| Wrong or misplaced section heading (demographic heading on map questions; one instruction copied onto a whole section) | Heading ranges are parsed the same way; an item outside a heading's printed range cannot carry it. |
| Options taken from another item; an option continuing on the next page; two identical options; option A holding the end of the stem | Options identical to another item's options, fewer than four options, duplicate options, and an option that reads as a sentence continuation are flagged. |
| Unreadable characters (`[?]`, replacement marks, lost minus signs) | Flagged with the exact characters. |
| Tables and figures dropped from the stem | A stem that refers to "the table/graph/figure/map below" without a transcribed table or `has_diagram` is flagged. |
| Items never extracted, or pages missing from the source | Expected item range against loaded items, and printed page numbers against the photo count, reported per paper. |
| Page-spread bleed, numeric misreads, repeated text (see chemistry notes) | Repeated-line and cross-page-text checks already sketched in the chemistry fixes, generalised. |

Every flagged item goes to a re-read step: the vision model is given the item's photo plus the neighbouring pages and
the specific fault, and returns corrected stem, options, section and passage link. The extraction prompt itself is also
changed to ask for complete dialogues, heading ranges and passage boundaries, so fewer items need a re-read.

## Part 4: answers

1. Publisher answer sheets are read with the existing `keyvision` step and stored as `publisher_key`.
2. Every question is solved twice, independently (the same two-solver method used for the national exams: a first
   solver that re-reads the photo, and a blind second solver that never sees the first answer). A third solver settles
   disagreements; an answer is accepted only when two of three agree and none reports a problem with the printed
   question.
3. Faulty printed questions get the existing `printed_issue` note (no correct option / several correct).
4. A solver result that disagrees with a publisher key is listed for the user, as with official keys.
5. Records go to `backend/evaluation/` and are applied by the repeatable loaders, locally first, then to production.

## Part 5: serving (backend)

- `GET /esslce/papers` returns `exam_kind`, `provider`, `title`, and accepts `?kind=national|pilot|model`; the cover
  endpoint shows the title.
- Question payloads carry the paper title, so the web app, bot and inline quiz no longer build "ESSLCE {year}" labels.
- `unit_stats`, `per_year` unit frequencies and `bank_lookup` ("this question is from the national exam") filter on
  `exam_kind == 'national'`. Daily challenge, diagnostic, spaced review, mistakes and unit practice use all kinds.
- Mock-exam timing (`duration_minutes`) is read from each cover page.

The bot menus and web pages for the three lists come in the next phase, together with the mobile app.

## Order of work

1. Migration and model change, all callers migrated, tests (backend and bot).
2. `audit.py` checks with tests built from the real faults recorded in `backend/evaluation/`, and the re-read step.
3. Run the checks on the existing national papers to measure what they still catch.
4. Intake: dedupe, rename, manifest; list anything that needs the user.
5. Extract, audit and re-read, then load the pilot exams (fewer, and EAES-made), then the model exams.
6. Keys, two-solver solving, tie-break, user review of disagreements with publisher keys.
7. Apply locally, then production; index; commit.

## Open points for the user

- The HTML file `EUEE_MASTER_CLASS_MATH_MODEL_EXAM.html` is a web page, not a booklet: load it if it contains a full
  exam, otherwise skip it.
- Files whose year or publisher cannot be determined will be listed before loading.

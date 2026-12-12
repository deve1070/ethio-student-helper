# ESH Implementation Roadmap

Audit date: 2026-12-09. Branch: `dev` at `293bfd7`, with uncommitted practice-generator work in the
working tree (`backend/practice/*`, `scripts/generate_questions.py`) that this audit did not touch.

Every number below was measured during this audit, not estimated. Database figures come from
read-only aggregate queries (`SET TRANSACTION READ ONLY`) against the production Supabase database,
which is what `backend/.env` points at. Test results come from running every `backend/test/test_*.py`
script with the database URLs and API keys overridden, so no test could reach production or a paid model.

Status legend used throughout:

| Tag | Meaning |
|---|---|
| **Built** | Implemented and working; reuse as is. |
| **Partial** | Exists but incomplete or unreliable for the stated requirement. |
| **Missing** | Not implemented. |
| **Investigate** | Cannot be decided from the code; needs your input or a data check. |
| **Future** | Architecture should allow it; do not build now. |

---

## 1. Existing architecture

### 1.1 Components

```
React 19 + Vite PWA (Vercel) ──┐
                               ├──► FastAPI backend (Railway, one uvicorn worker)
Telegram bot (Railway worker) ─┘        │
                                        ├──► Supabase Postgres: relational tables + pgvector (langchain_postgres)
                                        ├──► Supabase Storage: exam page photos, payment receipts
                                        ├──► Groq  openai/gpt-oss-120b   (drafting answers, solving, planning)
                                        ├──► Gemini gemini-3.8-flash     (independent verifier / cross-checker)
                                        └──► fastembed (local ONNX BGE model) for embeddings
```

- **Backend**: FastAPI, 14 routers under `/v1/*`, SQLAlchemy 2, Alembic (15 migrations, head
  `d0e1f2a3b4c5`, applied in production by Railway's `preDeployCommand`).
- **Vector store**: `retriever/vectorstore.py` wraps `langchain_postgres.PGVector` over the same
  Supabase database. Two live collections: `textbooks` (26,239 chunks) and `esslce_exams` (2,419
  questions). The embedding table has a GIN index on metadata and **no approximate-nearest-neighbour
  index** (no HNSW/IVFFlat), so each search is a filtered sequential scan. That is acceptable at
  26k rows; it becomes a latency problem somewhere past a few hundred thousand.
- **Textbooks**: 39 MoE textbooks, Grades 9–12 (Geography Grade 11 is missing because its page-offset
  detection fails). Every chunk row in Postgres (`chunks`) is joined to its vector by `vector_id`, which
  is how citations get real page numbers.
- **Three separate question systems**, kept separate on purpose:
  1. `QuizQuestion` (`db/models_practice.py`): LLM-generated Grade 9–12 practice questions,
     quote-verified before activation. **0 rows in production**; the generator is being reworked in
     the uncommitted changes.
  2. `Esslce*` tables (`exams/models.py`, `exams/store.py`): past national-exam papers.
  3. `ExamQuestion`/`ExamAnswer` (`db/models.py`, `exams/cache.py`): the "solve any question I
     photograph" cache. **0 rows in production.**
- **Clients**: the PWA (≈7,500 lines TypeScript, 30 screens, KaTeX math, SSE streaming, PDF export,
  English/Amharic) and the Telegram bot (practice, ESSLCE, mass daily practice, payments admin).
- **Tests**: 25 standalone scripts, in-memory SQLite, every LLM stubbed. **All 25 pass**, including
  `test_exam_route.py`, which CI still skips for a fixture gap that no longer exists.

### 1.2 LLM answer paths (where hallucination can enter)

| Path | Pipeline | Grounding gate | Status |
|---|---|---|---|
| `POST /v1/explain` (textbook Q&A) | LangGraph: relevance check (Groq) → draft (Groq) → citations (word overlap) → verify (Gemini) → up to 2 drafts | Verifier only; no quote check | **Partial** |
| `POST /v1/exam/solve` (photo/typed question) | Same graph as `/explain`, plus an embedding-similarity answer cache | Same as above; FAIL answers are not cached | **Partial** |
| `exams.cli solve` (propose keys for past papers) | Groq answers, must quote the excerpt verbatim (`quote_in_passage`); maths/physics/chemistry/SAT: generated code is executed and must reproduce the option; Gemini repeats the solve blind | Strong | **Built** |
| `POST /v1/esslce/elaborate` | Same quote gate / code-execution gate as solve; cached per question | Strong | **Built** |
| `POST /v1/esslce/ask` (follow-up chat) | Prompt-only instruction to stay in context | None checked | **Partial** |
| Wrong-option notes (`explanations/wrong_choice.py`) | One LLM call, told the key is settled | None checked | **Partial** |
| Study notes (`notes/store.py`) | Every section must carry a verbatim supporting quote | Strong | **Built** |

---

## 2. Current feature inventory

| Area | Feature | Status | Evidence |
|---|---|---|---|
| Accounts | Phone/email signup, JWT (14-day, no refresh), Telegram link, password reset via Telegram, rate limiting | Built | `api/routes_auth.py` |
| Accounts | Admin role (`users.is_admin`), bot service token | Built | `auth/dependencies.py` |
| Accounts | Grade, stream, subjects, exam date, school, referral | Built | `users` columns |
| Accounts | Educational track, institution/program, multiple enrollments | Missing | — |
| Textbook RAG | Grade+subject filtered vector search, broad-question decomposition | Built | `retriever/` |
| Textbook RAG | Cross-grade retrieval | Partial | Exam solve uses it; `/explain` does not |
| Textbook RAG | Lexical/hybrid search, reranking, score thresholds | Missing | BM25 exists only for the unused upload flow |
| Textbook RAG | Answer outcome labels (supported / insufficient / ambiguous / conflicting) | Missing | Only `is_relevant` and PASS/FAIL/ERROR |
| Textbook RAG | Logging of questions, retrieved chunks, verdicts | Missing | No table; no evaluation data exists |
| Textbook RAG | Evaluation dataset and repeatable quality measurement | Missing | Tests stub every model |
| Exam bank | Photo → vision transcription → validation → load | Built | `exams/extract.py`, `load_paper` |
| Exam bank | Answer keys: file import, manual, AI-proposed with cross-check | Built | `attach_key`, `solve_paper` |
| Exam bank | Review states | Partial | One linear `review_status` (4 values) |
| Exam bank | Separate approval of content / answer / explanation / figure | Missing | — |
| Exam bank | Reviewer audit trail | Partial | `reviewed_by` is a free-text string, often empty |
| Exam bank | Completeness report | Partial | `exams.cli status` (CLI only); expected range is operator-typed |
| Exam bank | Admin review interface | Missing | CLI and direct SQL only |
| Exam bank | Paper-level publication status | Partial | Column exists; all 76 papers still `extracted` |
| Exam bank | Diagrams via the real page photo | Built | `question_page_image` |
| Exam bank | Exam types (past / model / mock / pilot) | Missing | Papers have no type |
| Exam bank | Item types other than 4-option MCQ, sub-questions | Missing | `options` is always exactly 4 |
| Student exam | Practice by year/unit/skill, full timed paper, summary, mistakes, spaced review, readiness | Built | `api/routes_esslce.py` |
| Student exam | Persisted exam session with server-side timing | Missing | Only per-answer rows with `mode="exam"` |
| Engagement | Mass daily practice, leaderboards, nudges, trials, referrals, schools | Built | — |
| Payments | Receipt photo + vision check + Telegram admin approval | Built | — |
| Clients | PWA, Telegram bot | Built | — |
| Clients | Flutter mobile, separate web app | Missing | — |
| Tracks | University freshman | Missing | — |
| Tracks | UAT | Future | — |

---

## 3. Problems and gaps

### 3.1 AI answer reliability

These are ordered by how likely they are to put a wrong statement in front of a student.

**R1. The `/explain` verifier passes claims the textbook never states.** The Gemini verifier prompt
(`agents/verification_agent.py`) says: *"Judge claims the CONTEXT does not mention with your own
knowledge. A correct claim is fine even if the CONTEXT never mentions it."* So "verified" means
"Gemini believes it", not "the textbook supports it". This is the mechanism behind your report of
answers not supported by the materials.

**R2. The answer format deliberately mixes sourced and unsourced text.** The drafting prompt
(`agents/research_agent.py`) asks for a textbook part and an "Explained further" part that may use the
model's own knowledge. Both arrive as one Markdown string, so the student cannot tell which sentences
the textbook supports.

**R3. Failed answers still ship.** After two drafts that both fail verification, the workflow appends
"a fact-check flagged some details" to the answer and returns it. When the verifier itself cannot run
(Gemini overloaded; its budget is one try and 25 s), the answer ships with a softer note. Neither case
is withheld.

**R4. `/exam/solve` ignores the past-paper bank.** A student who photographs a past ESSLCE question gets
an answer re-derived from textbook chunks, even when that exact question has an approved key in
`esslce_questions`. The `esslce_exams` vector index (2,419 approved questions) is written by
`index_questions` but **no serving path reads it**.
**Fixed 2026-12-10:** `/exam/solve` now looks the question up in the bank before the cache
(`exams/bank_lookup.py`, source `exam_bank`, free). A match also needs all of the question's options in the
student's text and exactly the question's numbers. Measured on 200 real past questions (stem + options)
and 45 copies with one stem number changed: every match was the same question, and 0 changed copies
matched. With the stale index (2,419 of 4,336 approved questions) 105 of 200 were found; after
rebuilding it on the local copy, 200 of 200. Production needs the same rebuild (`exams.cli index` for
every paper) after the next deploy.

**Solve run 2026-12-09 (local copy only):** 34 questions answered, 13 approved by two-model agreement,
1,374 still unanswered. Groq's free tier caps `gpt-oss-120b` at 200,000 tokens per day, about 150
questions; it ran out during the second paper. At that rate the rest takes about 10 days of daily runs.

**R5. The solve cache can return the answer to a different question.** `exams/cache.py` returns a
cached answer when the embedding distance is below 0.15. Two maths questions that differ only in a
number ("2x = 6" vs "2x = 8") embed almost identically, so the second student receives the first
student's answer. The cache is empty in production today, so this has not yet happened.
**Measured 2026-12-09** (`python -m evaluation.run --suite cache_neardup`): 300 approved maths, physics and
chemistry stems, each with one number changed (a gas volume, a matrix entry, an exponent). **All 300** fall
under the 0.15 threshold; the median distance is 0.011. The cache would serve the wrong answer every time.
**Fixed 2026-12-09:** `exams/cache.py` now also requires the same numbers in the same order, and checks the
5 nearest cached questions. Re-measured: 0 of 300 changed copies served, identical questions still served
(tests: `test/test_exam_cache.py`).

**R6. Relevance is judged only by an LLM label.** The relevance step labels the top 6 chunks
CAN_ANSWER / PARTIAL / NO_MATCH; PARTIAL proceeds to a full answer. No retrieval-score threshold
exists, so a weakly related chunk set still produces a confident-sounding answer.

**R7. Retrieval is narrower than the question.** `/explain` filters to exactly one grade and subject.
A Grade 12 student asking about a topic taught in Grade 11 gets no Grade 11 chunks. Retrieval is
vector-only; exact terms (a formula name, a chemical symbol, a historical name) are poorly matched by
dense embeddings alone.

**R8. Citations are chosen by word overlap, not by claim.** `select_cited_documents` scores retrieved
chunks by shared words with the final answer. A citation shows a page that shares vocabulary with the
answer; it does not show which sentence came from where.

**R9. Follow-up chat and wrong-option notes are unchecked.** `/esslce/ask` relies on the instruction
"say you don't know". Wrong-option notes are a single unverified call.

**R10. The quote gate proves existence, not support.** For exam solving and elaboration,
`quote_in_passage` proves the quoted sentence exists in the excerpt. It does not prove the sentence
implies the chosen option. The blind second-model solve reduces, but does not remove, this risk.

**R11. Nothing is measured.** There is no log of real questions and outcomes, and no labelled
evaluation set. Any claim that a change reduced hallucination is currently unverifiable.

### 3.2 Exam bank completeness and approval

Production totals: **76 papers, 6,115 questions, 4,323 approved (71%)**.

| Gap | Count | Detail |
|---|---|---|
| Questions with no answer at all (`needs_key`) | 1,408 | Concentrated in 2014 "tikmt" sittings and 2018 social-science papers |
| Keyed, awaiting review (`needs_review`) | 384 | 203 of these have a diagram |
| Item numbers missing from their paper | 108 | Across 11 papers; English 2016 (27), English 2017 (29), Physics 2014 tikmt (18), Maths 2017 (11 + 7) |
| Papers with zero approved questions | 9 | All six 2014 "tikmt" papers, Chemistry 2014, Maths 2013, SAT 2014 round 2 |
| Diagram questions approved | 12 of 259 | 247 diagram questions are not available to students |
| Questions with a stored explanation | ≈255 of 4,323 approved | The rest rely on on-demand `/elaborate` (36 cached so far) |

**E1. One linear status cannot express the real states.** `review_status` is `needs_key | needs_review |
approved | rejected`. A question whose text is fine but whose answer is missing is `needs_key`, the
same state as a question never read by anyone. You cannot approve the content while the answer is
pending, or approve the answer while the figure is pending.

**E2. Answer provenance is not trustworthy as labelled.** Of the approved questions:

| `reviewed_by` | Count |
|---|---|
| `bulk_audit` | 1,996 |
| *(empty)* | 1,730 |
| `official_key_2006` … `official_key_2010` | 584 |
| `claude` | 11 |
| `ai_crosscheck` | 2 |

**Confirmed by you (2026-12-09):** the 2005–2010 papers came with answer keys; every other answer was
produced by AI. Measured split of the approved questions students see today:

| Papers | `answer_source` | Approved | Actual origin |
|---|---|---|---|
| 2005–2010 | `official_key` | 2,238 | Key shipped with the paper |
| 2013 onward | `manual` | 1,861 | **AI** (labelled as human-keyed) |
| 2013 onward | `ai_derived` | 224 | AI, through the quote/code gate |

So 2,085 of the 4,323 approved answers (48%) are AI answers, and 1,861 of them carry a label that says a
person keyed them. The `manual` answers also never passed the quote-must-exist or code-execution gate that
`solve` applies.

**Decided (D18):** the labels are not changed and students are not told an answer was AI-produced. The
plan instead makes those answers trustworthy: every answer whose source is not `official_key` is treated
internally as AI-derived and re-verified in Phase 0 (see the Phase 0 table).

**E3. Two-model agreement approves with no human.** `solve_paper` sets `review_status='approved'`
whenever Groq and Gemini independently pick the same option. 78 questions carry `agreed`. Agreement
between two models is evidence, not verification, and the student sees these exactly like a keyed
answer (decision D1).

**E4. Completeness is only as good as a typed number.** `expected_last` comes from the operator's
`--expected` argument, which defaults to `(1, 100)`. Nothing records whether "100" was read from the
paper's cover or was the default, so "complete" can be wrong in both directions.

**E5. Partial papers are offered as full timed exams.** `/v1/esslce/papers` lists any paper with at
least one eligible question, with the paper's full duration. English 2018 (16 of 100 approved) is
offered as a 100-question-length exam of 16 questions with no indication it is partial.

**E6. The exam vector index is stale.** It holds 2,419 questions against 4,323 approved, and stores
`review_status` in its metadata, which goes out of date the moment an approval changes.

**E7. Corrected:** the six 2014 papers carry `round='tikmt'` (the Tikimt sitting), which is the right
column. No fix needed.

### 3.3 Other technical debt

- **Local development writes to production.** `backend/.env` points `DATABASE_URL` at the production
  Supabase database. Any local CLI run (`exams.cli load --replace`, `solve`, ingestion) changes live
  data. This is the highest-risk operational item found.
- CI skips `test_exam_route.py` for a fixed problem.
- Several routes return untyped `dict`s (`/subjects`, `/papers`, `/units`), which makes generated
  client code (needed for Flutter) less useful.
- Diagram images are sent as base64 inside JSON (`diagram_image_base64`), which prevents client
  caching and bloats responses on mobile data.
- No refresh tokens: a 14-day JWT, then a forced re-login. Acceptable on web, poor on mobile.
- Subjects, streams and grades are hardcoded sets in `config/constants.py`. Fine for one track; they
  must become data before a second track arrives.

---

## 4. Proposed target architecture

The target is the current system with five additions, not a rebuild:

1. **One grounded-answer pipeline** shared by `/explain`, `/exam/solve` and `/esslce/ask`, producing a
   structured answer with per-claim support and a rule-computed outcome label.
2. **A multi-dimension review model** for exam items, with an append-only review log and explicit answer
   provenance.
3. **Exam papers generalized by type and track**, using the existing `esslce_*` tables extended with new
   columns, not a parallel table family.
4. **Tracks and enrollments** as data, with one authorization helper every content query goes through.
5. **A hardened, typed `/v1` API contract** that a Flutter app and a web app can both generate clients from.

What is reused unchanged: ingestion, the textbook vector collection and its 26,239 embeddings, the
extraction pipeline, `quote_in_passage`, `run_verification_code`, the cross-model solve, the citation
join (`retriever/citation.py`), elaborations, study notes, practice, payments, mass practice, the bot.

---

## 5. AI reliability strategy

### 5.1 Intuition

Today, "verified" means a second model agreed. The goal is that every sentence shown as fact is either
(a) traceable to a quoted textbook or exam sentence, checked by code, or (b) visibly marked as
explanation. Whether an answer is shown at all is decided by rules over measurable signals, not by the
model's opinion of itself.

### 5.2 Mechanism

The pipeline below replaces the body of `AgentWorkflow` and keeps its streaming interface, so
`/explain`'s server-sent progress events keep working. It needs no more LLM calls per answer than today
(today: optional planner, relevance, draft, verify, plus up to one retry draft and verify).

| Stage | What runs | Uses | New or reused |
|---|---|---|---|
| 0. Known-question lookup | For `/exam/solve` only: search `esslce_exams` with the question text; accept a hit only if the stem matches after number normalization (every number in the student's text equals the stored stem's numbers) and the DB row is currently eligible. Return the stored answer with its provenance label. | pgvector + Postgres | New; fixes R4, R5 |
| 1. Retrieve | Vector search over the student's grade **and** lower grades of the same subject, plus Postgres full-text search (`tsvector` on chunk text) over the same filter, merged by reciprocal-rank fusion. | pgvector + Postgres FTS | Extends `retriever/` ; fixes R7 |
| 2. Evidence sufficiency | Deterministic first: if the best fused score is below a threshold θ_ret (θ_ret = minimum retrieval score, tuned on the evaluation set), return **RETRIEVAL_FAILURE** without an LLM call. Otherwise one LLM call that, for each part of the question, names the excerpt numbers that answer it, or "none". Also flags ambiguity (the question can be read two ways). | Groq | Replaces `RelevanceChecker`; fixes R6 |
| 3. Draft as structured claims | The drafting model returns JSON: a list of claims, each `{text, kind, excerpt_index, quote}` where `kind` is `sourced` (stated in an excerpt), `derived` (follows by reasoning or calculation from sourced claims) or `explanatory` (teaching aid, analogy, example). | Groq | Changes `ResearchAgent` prompt; fixes R2, R8 |
| 4. Deterministic checks | Every `sourced` claim's quote must pass `quote_in_passage` against its cited excerpt, else it is downgraded to `explanatory` or dropped. For calculation subjects, the existing `run_verification_code` path checks the numeric result. | Python | Reuses existing gates |
| 5. Independent entailment check | Gemini receives each `sourced` and `derived` claim with its excerpt and answers, per claim, `entailed`, `contradicted` or `not_in_excerpt`. It is **not** asked for its own knowledge. A `contradicted` claim is removed. `explanatory` claims are checked only for contradiction with the excerpts. | Gemini | Rewrites `VerificationAgent` prompt; fixes R1 |
| 6. Outcome label | Computed by rules from stages 0–5 (table below). Decides what is shown and whether it is cached. | Python | New; fixes R3 |
| 7. Metrics | One `answer_metrics` row per request with **no question text, answer text or user id** (D11): subject, grade, label, top retrieval score, number of claims per verdict, model ids, latency. Enough to watch label rates and failures over time; the evaluation datasets carry the content | Postgres | New; fixes R11 in part |

**Outcome labels** (your list, made computable):

| Label | Rule | Shown to the student |
|---|---|---|
| `SUPPORTED` | ≥1 sourced claim, all sourced claims entailed, none contradicted, one textbook | Answer, citations per claim |
| `SUPPORTED_MULTI` | As above, entailed claims from ≥2 distinct textbooks or units | Same, with each source |
| `REASONED` | Premises entailed; conclusion is `derived` and either code-verified or checked as following from them | Answer, with "worked out from your textbook" marking |
| `INSUFFICIENT_EVIDENCE` | Sufficiency stage found parts with no excerpt, or no sourced claim survived | What the textbook does cover, plus a plain statement of what it does not; no invented answer |
| `AMBIGUOUS_QUESTION` | Sufficiency stage flagged two readings | The two readings, asking the student to choose |
| `RETRIEVAL_FAILURE` | Fused score below θ_ret, or zero chunks | "Your textbook doesn't seem to cover this"; suggest other grade/subject |
| `CONFLICTING_SOURCES` | Two excerpts entail contradicting claims | Both statements with both citations; no single verdict |
| `UNVERIFIED` | Stage 5 could not run | Answer with an explicit "not checked" banner; never cached; retry offered |
| `KNOWN_QUESTION` | Stage 0 hit | Stored answer with its provenance (official key / reviewed / AI-proposed) |

The client renders `sourced`/`derived` claims under "From your textbook" and `explanatory` claims under
"Explanation", so the R2 mixing ends. This is a visible change to how answers look and to how often the
app declines; it needs your approval (decision D13).

**Follow-up chat (`/esslce/ask`)**: run stages 4–5 on the reply against the question, its elaboration
excerpt and the key; contradicted sentences are removed and the reply is labelled. This adds one Gemini
call per chat turn. Cheaper alternative: label every chat reply "discussion, not checked" and leave it as
is. Recommendation: the check, because the chat is where students ask "but why isn't it C?".

**Solve cache**: add the same number-equality condition as stage 0 before returning a cached answer.

### 5.3 Alternatives considered

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **A. Structured claims + deterministic quote gate + entailment verifier** (above) | Reuses gates already proven on the exam path; labels computed by rules; per-claim citations | Longer prompts; JSON parse failures need handling (the project already has `parse_json_object`) | **Recommended** |
| B. Keep current graph, tighten the verifier prompt only | One-line change, fast | Still cannot show which sentence is sourced; still ships FAIL answers | Do as a first quick win inside Phase 1, not as the end state |
| C. Add more agents (planner, critic, judge) | Looks thorough | More calls on an 8,000-token-per-minute free tier means more 429 waits; no added evidence | Rejected |
| D. Extractive-only answers (quote passages, no generation) | Zero hallucination | Poor teaching value; students ask "explain" | Rejected as default; used as the `INSUFFICIENT_EVIDENCE` fallback content |
| E. Fine-tune or switch to a larger model | Might reduce errors | Does not make support visible; cost | Out of scope |

### 5.4 Evaluation (built before any pipeline change)

A baseline is measured on the current pipeline first, so every later change has a number to beat.

| Dataset | Source | Size target | Measures |
|---|---|---|---|
| **Keyed MCQ set** | Approved 2005–2010 ESSLCE questions with `official_key` answers (2,238 available) | 300, stratified by subject and year | Answer accuracy against the key; abstention rate |
| **Free-text set** | The same questions rewritten without options, plus questions written by you or teachers in the style students ask (student questions are not stored, D11), each with a hand-written reference answer and the textbook page | 150 | Claim support rate, citation correctness |
| **Unanswerable set** | Questions on Geography Grade 11 (the book is not ingested), off-syllabus topics, and questions with a deliberately changed fact | 80 | Correct refusal rate; false-answer rate |
| **Ambiguous set** | Hand-written under-specified questions | 30 | Ambiguity detection |
| **Near-duplicate set** | Pairs of maths/physics questions differing only in numbers | 40 pairs | Cache and stage-0 false matches (must be 0) |

Metrics, reported per subject by `python -m eval.run --suite <name>` into `eval/reports/<date>.json`:

| Metric | Definition |
|---|---|
| Accuracy | Correct answers ÷ answered questions (keyed set) |
| Coverage | Answered ÷ total (abstentions count against coverage, not accuracy) |
| Unsupported-claim rate | Claims shown as sourced whose quote is not in the cited chunk, or that a human rater marks unsupported, ÷ sourced claims shown |
| Citation precision | Citations whose page actually contains the supporting text ÷ citations shown |
| False-answer rate | Unanswerable questions given a substantive answer ÷ unanswerable questions |

Caveat on the keyed set: the 2005–2010 exams were written for the previous curriculum, and the ingested
textbooks are the current ones. A keyed question can fail because the topic is no longer in any book,
not because the pipeline erred. Each failure is tagged "no supporting chunk retrieved" or "chunk
retrieved, answer wrong", and only the second counts as a pipeline error. The keys stay correct either way.

Human rating: 50 answers per run are rated by you or a teacher on a fixed rubric. An automatic metric
alone is not reported as "hallucination reduced". Evaluations run against real models, so they are a
manual or nightly job, not part of the per-commit CI.

---

## 6. Exam approval and completeness strategy

### 6.1 Item review model

Replace the single `review_status` column with separate dimensions, each with its own approval.
All callers (`eligible`, `eligible_filter`, `index_questions`, mass challenge selection, the bot, routes)
migrate in the same change; no compatibility column is kept.

| Column on `esslce_questions` | Values |
|---|---|
| `content_status` | `extracted`, `needs_reconstruction`, `needs_review`, `approved`, `rejected` |
| `answer_status` | `missing`, `proposed`, `needs_review`, `approved`, `disputed` |
| `answer_provenance` | `official_key`, `expert_verified`, `teacher_keyed`, `ai_crosschecked`, `ai_proposed` |
| `explanation_status` | `none`, `ai_generated`, `reviewed` |
| `media_status` | `not_needed`, `needs_figure`, `page_photo`, `figure_reviewed` |
| `publication` | `draft`, `published`, `temporarily_unavailable`, `withdrawn` |

`answer_provenance` meanings. These are **internal only** (D18): admins and reviewers see them, students
see no origin label on any answer. The one rule that still applies to students is that no answer is ever
called "official" or "verified" in the app unless its provenance is `official_key` or `expert_verified`.

| Value | Meaning |
|---|---|
| `official_key` | From a key published with the paper by its issuer |
| `expert_verified` | A named reviewer with subject expertise checked it |
| `teacher_keyed` | A named person keyed it from the paper |
| `ai_crosschecked` | Two models agreed independently and passed the quote/code gate |
| `ai_proposed` | One model, gate passed, not cross-checked |

New columns are filled from what is actually known. The existing `answer_source` values stay as they
are (D18). Every non-`official_key` answer on a 2013+ paper gets `ai_crosschecked` or `ai_proposed`
according to its Phase 0 re-verification result, not `teacher_keyed`.

**Availability rule** (one function, one SQL filter, as today): a question is served when
`content_status='approved'`, `publication='published'`, `media_status` is not `needs_figure`, and
`answer_status='approved'`. Whether `ai_crosschecked` and `ai_proposed` answers may be published, and in
which modes (practice only, never in timed mocks or leaderboards), is decision D4.

**Review log**: new append-only table `question_reviews(id, question_id, dimension, from_value,
to_value, reviewer_user_id, reviewer_label, note, created_at)`. `reviewer_user_id` is a foreign key to
`users`, so approvals stop being anonymous strings. Every status change goes through one function in
`exams/store.py` that writes the log row.

**Data migration (non-destructive)**: new columns are added and filled from existing values; nothing is
deleted. Mapping:

| Old state | New state |
|---|---|
| `needs_key` | content `needs_review`, answer `missing` |
| `needs_review` + key | content `needs_review`, answer `needs_review`, provenance from `answer_source` |
| `approved`, `official_key` | content `approved`, answer `approved`, provenance `official_key` *(pending D3)* |
| `approved`, `manual` | content `approved`, answer `approved`, provenance per D2 |
| `approved`, `ai_derived`, cross-check agreed | provenance `ai_crosschecked`; publication per D1 |
| `approved`, no reviewer recorded | as above, plus a log row with `reviewer_label='unrecorded'` |
| `has_diagram` with page photo | media `page_photo` |

The old `review_status` column is dropped in a **separate later migration** after the new code has run
in production for a week, so a rollback in that week only needs the code reverted. Rollback procedure:
`alembic downgrade -1` drops the new columns and table; the old column is untouched until the drop.

### 6.2 Completeness

New paper columns: `expected_count`, `expected_count_source` (`printed`, `operator`, `unknown`),
`exam_type`, `track_code`. A completeness function returns, per paper: expected count and its source,
extracted, content-approved, answer-approved, published, missing answers, needing review, flagged,
diagram-pending, and the list of missing item numbers. When `expected_count_source='unknown'`, the report
says "completeness cannot be verified" rather than computing a percentage.

Served by `GET /v1/admin/exams/completeness` and printed by `exams.cli status`.

Sub-questions: add `parent_question_id` (self foreign key) and `sub_label` ("a", "b", "i"), so a
written-response question with parts is one parent and several children. ESSLCE has none today; this is
for university papers.

### 6.3 Admin review interface

A desktop web screen per paper: the source page photo beside the transcribed item, with approve/reject
buttons per dimension, a keyboard flow for keying answers (press A–D, next), and a queue filtered by
"missing answer", "needs review", "has diagram", "missing items". It calls new `/v1/admin/*` endpoints
guarded by `require_admin`. Without this, the 1,408 + 384 backlog is cleared by CLI and SQL, which is
the current bottleneck.

### 6.4 Clearing the backlog (operations, not code)

| Work | Size | Method |
|---|---|---|
| Re-extract missing items | 108 items, 11 papers | Re-run extract on the specific pages |
| Key unanswered questions | 1,408 | `solve` (AI-proposed + cross-check) then human review in the admin screen |
| Review keyed questions | 384 | Admin screen |
| Review diagram questions | 247 | Admin screen, page photo already stored |

### 6.5 Alternatives considered

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **A. Separate status columns per dimension + review log** | Each decision independent; queryable; matches your list | Wider table; one migration touching every caller | **Recommended** |
| B. Extend the single `review_status` enum with more values | Smallest change | Combinations explode (content ok + answer missing + figure pending...) | Rejected |
| C. Generic review-task table (one row per pending decision) | Flexible workflow engine | Over-built for one admin; queries for "what can students see" get complex | Rejected |

---

## 7. Exam types and Grade 12 expansion

Add to `esslce_papers`: `exam_type` (`national_past`, `model`, `mock`, `pilot`, extendable as data),
`track_code`, `issuer` (e.g. "EAES", "Addis Ababa Education Bureau", a school name), and fix `round`/
`region` usage (E7). Unique key becomes subject + stream + year + round + region + delivery mode +
exam type + issuer.

**Table naming.** Two options:

| Option | Pros | Cons |
|---|---|---|
| **A. Keep `esslce_*` names, add columns** | No rename of 10 tables and their foreign keys (attempts, mass challenge polls, elaborations); smallest risk | Names say ESSLCE while holding model/mock/university papers |
| B. Rename to `exam_papers`, `exam_items`, … | Honest names | Conflicts with the existing `exam_questions` (solver cache) table; touches every query and migration; no functional gain |

Recommendation: A now. A pure rename can be a separate mechanical change later if you want it
(decision D6).

**Exam sessions.** New `exam_sessions(id, user_id, paper_id, mode, started_at, deadline_at,
submitted_at, item_ids, score, max_score)`. The server owns the deadline; answers after it are rejected.
`esslce_attempts` gains `session_id`. Results and per-unit weakness reuse `student_progress` and
`readiness`. A paper is offered as a timed mock only when every expected item is published; otherwise it
is offered as "Practice set: 16 of 100 questions" (decision D15).

**Content sourcing.** Model, mock and pilot papers have the same licensing question as past papers
(decision D12).

---

## 8. Student-track strategy

### 8.1 Model

| Table | Purpose |
|---|---|
| `tracks(code, name, active, config)` | `secondary` (or `esslce_g12`, per D7), `university_freshman`, `uat` (inactive) |
| `student_enrollments(id, user_id, track_code, level, stream, institution_id, program_id, is_primary, started_at, ended_at)` | A student's track history; several rows allow multiple or changed tracks |
| `institutions(id, name, kind)` | Universities (and later schools; the existing `schools` table stays for the growth feature) |
| `programs(id, institution_id, name)` | Departments/programs |
| `courses(id, code, name, institution_id NULL, track_code)` | `institution_id` NULL means a nationally common course |
| `course_enrollments(user_id, course_id, term)` | Which courses a freshman takes |

`users.grade_level` and `users.stream` move into the primary enrollment, with all callers migrated
(`subject_visible`, practice, notes, progress, study plan, bot) in the same change.

### 8.2 Content isolation

Every content row carries `track_code`: papers (column), textbooks (column), courses (column), and the
vector metadata (a `track` key backfilled onto the 26,239 textbook vectors by a JSONB update; the
embeddings themselves are not recomputed, decision D14). One helper, `content_scope(user)`, returns
the filter for the student's active enrollment; every listing route and retrieval call uses it. Tests
assert that a freshman token gets 403/empty results on every ESSLCE route and vice versa.

### 8.3 Registration

Signup gains a track choice. Track-specific onboarding: secondary asks grade, stream, subjects, exam
date (as today); freshman asks institution, program, courses. Track change is a profile action that
ends one enrollment and starts another; history is kept, progress is never deleted.

### 8.4 Alternatives considered

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **A. Enrollment table** | Multiple/changed tracks; history; per-track level | One more join | **Recommended** |
| B. `users.track` column | Simplest | One track per user; history lost on change | Rejected (you asked about multi-track) |
| C. Separate user tables per track | Strong isolation | Duplicated auth, payments, referrals | Rejected |

---

## 9. Flutter and web migration strategy

**Decided (2026-12-09, D8):** students mostly install apps from Google Play, and you now have a Play
Console account and a domain. So the plan is a Flutter Android app (iOS-capable) for phones, plus a web
app that gives desktop users the full experience, including the study workspace in section 16. The web
app is the existing React code, given a real desktop layout. Sections 9.1–9.2 are kept as the reasoning
record. Optional: packaging the current PWA as a Play Store app (a Trusted Web Activity, days of work)
would give a store presence while the Flutter app is built. It would be withdrawn when Flutter ships.

### 9.1 First, a challenge to the premise

`docs/dev_plans/mobile_app_plan.md` recorded PWA as the decision on 2026-10-21. Before spending months
on a rewrite, the reason for leaving the PWA decides the right answer:

| If the problem is… | Cheapest fix |
|---|---|
| Not being in the Play Store | Package the existing PWA as a Trusted Web Activity (Android Play Store app from the same code): days, not months |
| Install friction, home-screen icon | Same as above |
| Push notifications | Web Push works on Android Chrome; the bot already delivers nudges |
| Offline exams on poor connections | Needs real offline storage and sync: favours native (Flutter) |
| Performance on low-end Android phones | Favours Flutter for mobile |
| Camera, file system, background work | Favours Flutter |

This is decision D8.

### 9.2 If Flutter is chosen

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| A. Flutter mobile + Flutter Web | One codebase | Flutter Web downloads ≈2–3 MB of engine before first paint (costly on Ethiopian mobile data); weaker text selection, accessibility and SEO; LaTeX support in Flutter (`flutter_math_fork`) covers less than KaTeX | Not recommended |
| **B. Flutter mobile + the existing React app kept as the web app** (PWA install features removed when Flutter ships) | 7,500 lines of working web code kept; KaTeX stays; each platform native to its medium | Two UI codebases | **Recommended** |
| C. Flutter mobile + new web framework (e.g. Next.js) | SEO | Rewrites a working web app for no stated gain | Rejected |

Shared logic between the two clients comes from the API contract, not shared UI code: FastAPI's OpenAPI
schema generates a Dart client (`openapi-generator`) and TypeScript types (`openapi-typescript`), so both
clients break at build time if the contract changes.

### 9.3 Backend prerequisites (small, additive, under `/v1`)

- Typed response models on every route still returning `dict`.
- Refresh tokens: short-lived access token plus a rotating refresh token stored hashed in a new
  `refresh_tokens` table; the 14-day token keeps working for existing web sessions until it expires.
- Diagram and page images by short-lived signed Supabase Storage URLs instead of base64 in JSON.
- Mathematics: Flutter renders LaTeX with `flutter_math_fork`; anything it cannot render falls back to a
  server-rendered PNG (the backend already has `exams/latex_render.py` for the bot).
- Device registration for Firebase Cloud Messaging (a `devices` table already exists).
- `/v2` only for endpoints whose shape must break; none are known yet.

The PWA is not removed until the Flutter app has passed its acceptance tests and run in production.

---

## 10. Freshman track strategy

Built on the track model in section 8 and the generalized exam model in sections 6–7:

- **Learning materials**: the existing ingestion pipeline is keyed by grade and subject. It gains a
  course key (`course_id`), and chunks/vectors carry `track='university_freshman'` and `course_code`.
  Same retrieval and the same grounded-answer pipeline.
- **Past university exams**: same paper/item tables with `track_code='university_freshman'`, `issuer` =
  the university, and item types beyond MCQ (true/false, short answer, written response, matching), which
  is why section 6 adds `item_type`, variable-length options, an `answer` JSON column, `max_marks` and
  sub-questions.
- **Written-response grading**: rubric-based AI grading is a separate, harder reliability problem.
  Recommendation: freshman launch with auto-graded item types only; written answers show the model
  solution with its provenance label, and no AI score.
- **Course catalogue**: Ethiopia's first-year common courses are, to my knowledge, standardized
  nationally; this needs confirming with real course lists before the catalogue is seeded
  (**Investigate**).

---

## 11. Future UAT readiness

Nothing student-facing is built. Readiness consists of: a `uat` row in `tracks` (inactive), `exam_type`
and `track_code` columns that accept UAT papers, `item_type` covering its formats, and exam sessions that
take per-exam rules (sectioned timing, negative marking) from a `rules` JSON column on the paper.

**Defined (2026-12-09, D9):** UAT means the admission exams that individual universities set for
applicants: Addis Ababa University, Addis Ababa Science and Technology University, and Adama Science and
Technology University. This fits the model without new concepts. Each UAT paper has
`track_code='uat'`, `exam_type='institution_entrance'`, and `issuer` = the university, a row in the
`institutions` table from section 8 that the freshman track also uses. Each university sets its own
subjects, timing and marking, so those go in the paper's `rules` JSON, not in code. **Still needed
before building:** one sample paper per university, to confirm the item types (for example, whether any
are not multiple choice).

---

## 12. Database and API evolution

### 12.1 Migrations (all additive first; drops only in later, separate migrations)

| Migration | Contents | Phase |
|---|---|---|
| `answer_metrics` | New table, no question text or user id | 0 |
| `chunks_fts` | `tsvector` generated column + GIN index on chunk text (in the vector table or `chunks`, decided in Phase 1 by which one retrieval joins) | 1 |
| `exam_item_review_model` | New status/provenance columns, `question_reviews`, backfill | 2 |
| `exam_paper_types` | `exam_type`, `track_code`, `issuer`, `expected_count_source`, `rules`; unique key change | 2 |
| `exam_items_general` | `item_type`, `answer` JSON, `max_marks`, `parent_question_id`, `sub_label` | 2 |
| `exam_sessions` | New table, `esslce_attempts.session_id` | 4 |
| `tracks_enrollments` | `tracks`, `student_enrollments`, `institutions`, `programs`, `courses`, `course_enrollments`; backfill one enrollment per user | 3 |
| `refresh_tokens` | New table | 5 |
| `textbook_documents` | `textbooks` gains `page_offset`, `page_count`, `delivery_path`, `kind`, `track_code`, `publication`; new `reading_progress`, `bookmarks` | W1 |
| `highlights` | New table | W3 |
| `content_manager_role` | `users.is_content_manager` | 2 |
| `drop_review_status`, `drop_users_grade_stream` | Removals, one week after their replacements ship | 2, 3 |

Every migration is tested by restoring a production dump into a local Postgres, running `upgrade`,
running the test suite plus count checks (rows before = rows after), then `downgrade` and `upgrade` again.

### 12.2 API additions

| Endpoint | Phase |
|---|---|
| `/v1/explain` and `/v1/exam/solve`: responses gain `label`, `claims[]` with per-claim citations; existing `answer`/`citations` fields kept and filled | 1 |
| `/v1/admin/exams/*`: completeness, review queue, per-dimension decisions, key entry | 2 |
| `/v1/esslce/papers`: `exam_type`, `complete`, `published_count`, `expected_count` | 2 |
| `/v1/exam-sessions` (start, answer, submit, result) | 4 |
| `/v1/tracks`, `/v1/me/enrollments`, `/v1/institutions`, `/v1/courses` | 3 |
| `/v1/auth/refresh` | 5 |
| `/v1/library`, `/v1/study/ask`, `/v1/me/library/*` (section 16.4) | W1, W3 |

---

## 13. Phased roadmap

### Recommended order and why it differs from yours

Your order is kept for priorities 1–6 with three changes:

1. **Phase 0 (measurement and safety) comes first.** Priority 1 asks for measured improvement, which is
   impossible without a baseline, and local development writing to production is a risk to every later phase.
2. **The exam-type columns move into Phase 2**, because Priority 3 touches the same table and the same
   callers as the review-model migration; doing them together means one migration of every caller instead of two.
3. **Tracks (Priority 4) must finish before Flutter (Priority 5)**, so the mobile app is built once
   against the final API instead of being reworked. Backlog-clearing (Phase 2b) is reviewer time and
   runs in parallel with later code phases.

### Phase 0 — Baseline and safety

| | |
|---|---|
| Objective | Make change measurable and stop local runs reaching production |
| Features | ~~Local dev database~~ **done 2026-12-09** (see the note under this table); **re-verify the 2,085 AI answers** that students see: run each through the gated `solve` (quote must exist / code must reproduce the option) with the blind second-model check. Agreement with the stored answer keeps it published. Disagreement, or no gated answer, moves the question to `temporarily_unavailable` for review, so a likely-wrong answer stops being shown; `answer_metrics` table written by `/explain` and `/exam/solve`; `eval/` harness and the five datasets in §5.4; baseline report on the current pipeline; un-skip `test_exam_route.py` in CI |
| Files | `backend/.env*`, `db/models.py`, new migration, `agents/workflow.py` (trace write only), new `backend/eval/`, `.github/workflows/ci.yml` |
| Database | `answer_metrics` (new) |
| API | None visible |
| Dependencies | D3 (which keys count as gold), D10, D11 |
| Tests | Metrics row written per request and contains no question text or user id (stubbed models); re-verification on a fixture keeps agreeing answers and hides disagreeing ones; eval harness runs on a 10-item fixture offline |
| Acceptance | Baseline report exists with accuracy, coverage, unsupported-claim rate, citation precision, false-answer rate per subject; no local command can reach production without an explicit flag |
| Risks | Eval runs and re-verification consume free-tier quota; run in small batches. Re-verification may hide a few hundred questions until reviewed: the count is reported to you before any question is hidden |

**Built 2026-12-09:** CI no longer skips `test_exam_route.py`; `answer_metrics` table (migration
`f2a3b4c5d6e7`) written at every exit of `/v1/explain` and `/v1/exam/solve`; evaluation harness
`backend/evaluation/` with suites `solver`, `explain`, `unanswerable`, `cache_neardup`, datasets
`keyed_mcq` (250 official-key questions: 50 each of biology, chemistry, English, maths, physics, the only
subjects with 2005–2010 papers) and `unanswerable` (22 hand-written items to review and extend); offline
test `test/test_evaluation.py`. **Not yet run:** the three suites that call models, which share the Groq
quota with the unanswered-question solve run.

**Local development database (done 2026-12-09).** Docker container `esh-dev-db` (`pgvector/pgvector:pg17`,
volume `esh_dev_pgdata`, `127.0.0.1:5544`), restored from a production `pg_dump` of the `public` schema.
Row counts and the Alembic version match production. `backend/.env` points at it; the previous production
values are in `backend/.env.production` (git-ignored by the new `.env.*` rule). To refresh the copy, repeat
the dump and restore. The local backend still uses the real Groq, Gemini and Telegram credentials, so
local runs can still send real Telegram messages (for example payment notifications to admins).

### Phase 1 — AI answer reliability (Priority 1)

| | |
|---|---|
| Objective | No unsupported statement presented as textbook fact; every answer carries a rule-computed label |
| Features | 1a: stage 0 known-question lookup + number-equality guard on the solve cache. 1b: verifier prompt changed to entailment-only (quick win, measured alone). 1c: structured-claim drafting, quote gate, labels, FAIL answers withheld. 1d: hybrid cross-grade retrieval with θ_ret tuned on the eval set. 1e: chat reply checking. 1f: PWA and bot render claims in two sections with labels |
| Files | `agents/*`, `retriever/builder.py`, `retriever/decompose.py`, `exams/cache.py`, `api/routes_explain.py`, `api/routes_exam.py`, `api/routes_esslce.py` (`/ask`), `exams/store.py` (`ask_about_question`), `frontend/src/pages/explain/*`, `frontend/src/components/esslce/AskChatPanel.tsx`, `telegram_bot/*` |
| Database | FTS column + index (additive) |
| API | Additive fields on `/explain` and `/exam/solve` |
| Dependencies | Phase 0; D13 |
| Tests | Unit: label rules (one test per label), quote-gate downgrade, number-equality guard, contradiction removal. Integration: SSE stream still yields stages. Evaluation: full suite after each sub-step |
| Acceptance | Against the Phase 0 baseline: unsupported-claim rate and false-answer rate fall; accuracy on answered keyed questions does not fall; near-duplicate false matches = 0; coverage drop is reported, not hidden. Exact targets set once the baseline is known |
| Risks | Higher refusal rate may frustrate students (mitigated by showing what the textbook does cover); JSON output failures from the drafting model; latency |

### Phase 2 — Exam review model, types and completeness (Priorities 2 and 3, schema part)

| | |
|---|---|
| Objective | Every question's state, answer origin and reviewer is explicit and auditable; completeness is visible |
| Features | §6.1 review model and backfill; review log; §6.2 completeness; §7 exam type/issuer/rules columns; item-type generalization; partial papers shown as practice sets; exam vector index rebuilt from the availability rule and its `review_status` metadata removed (the DB is checked at serve time); admin API; admin review screen in the web app |
| Files | `exams/models.py`, `exams/store.py`, `exams/cli.py`, `api/routes_esslce.py`, `api/routes_mass_challenge.py`, `api/routes_channel.py`, new `api/routes_admin_exams.py`, `telegram_bot/esslce_flow.py`, `telegram_bot/mass_challenge.py`, `frontend/src/pages/esslce/*`, new admin pages |
| Database | Three migrations in §12.1 (additive), drop of `review_status` one week later |
| API | `/v1/admin/exams/*`; additive fields on `/papers` |
| Dependencies | D1, D2, D3, D4, D5, D6, D15 |
| Tests | Backfill test on a fixture of every old state combination; availability rule SQL = Python function on generated cases; review log written on every change; completeness on papers with gaps and with `unknown` expected count; a non-admin gets 403 on all admin routes; no unpublished question reachable from any student route, the bot or the channel |
| Acceptance | Migration run on a production copy: row counts unchanged, the number of student-visible questions equals the pre-migration count (or differs only by documented D1/D2 decisions); completeness report matches the numbers in §3.2 |
| Risks | Touches every exam caller; mitigated by one-week coexistence before the column drop |

**Phase 2b — Backlog clearing (parallel, operational).** §6.4. Acceptance: every paper either complete
or with each gap explained in its notes.

### Phase 3 — Tracks and enrollments (Priority 4)

| | |
|---|---|
| Objective | Students see only their track's content; multiple and changed tracks supported |
| Features | §8 tables; backfill one secondary enrollment per existing user; `content_scope(user)`; signup track choice; track-specific onboarding and dashboard sections; vector metadata `track` backfill |
| Files | `db/models.py`, `config/constants.py` (subject sets become data), `api/routes_auth.py`, every listing route, `retriever/builder.py`, `frontend/src/pages/onboarding/*`, `auth/Signup.tsx`, bot onboarding |
| Database | `tracks_enrollments` migration, later drop of `users.grade_level/stream` |
| API | `/v1/tracks`, `/v1/me/enrollments`; signup accepts a track |
| Dependencies | D7, D14 |
| Tests | Isolation matrix: every content route × every track; enrollment change keeps history; existing users see exactly what they saw before |
| Acceptance | All 56 existing users have one enrollment; no route returns cross-track content in the isolation matrix |
| Risks | Hidden places reading `users.stream` directly; grep plus the isolation tests catch them |

### Phase 4 — Exam sessions and Grade 12 expansion (Priority 3, student part)

| | |
|---|---|
| Objective | Timed mock exams with server-owned timing; model/mock/pilot papers browsable by type |
| Features | `exam_sessions`; start/answer/submit/result; results with per-unit weakness; type filter in paper browsing; first model/mock/pilot papers loaded |
| Files | `exams/models.py`, `exams/store.py`, new `api/routes_exam_sessions.py`, `frontend/src/pages/esslce/*`, bot |
| Database | `exam_sessions` migration |
| Dependencies | Phase 2; D12 for content |
| Tests | Deadline enforcement, resume after disconnect, scoring, a partial paper cannot start a timed session |
| Acceptance | A full mock runs end to end on web and bot with server-side timing; results match a hand-computed score |
| Risks | Content availability |

### Phase W1 — Study workspace on web (after Phase 1; parallel with Phases 2–4)

| | |
|---|---|
| Objective | Students read their textbooks in ESH and ask about the page they are on (section 16) |
| Features | Library, reader, AI panel with the fixed learning actions, citations that jump to the page, reading progress, bookmarks; page-image path for formulas and diagrams; hint-first modes (section 17) |
| Files | New `api/routes_library.py`, `api/routes_study.py`; `agents/*` (context-anchored retrieval and `style`/`mode` parameters); `db/models.py`; new `frontend/src/pages/library/*`; desktop layout in `AppShell.tsx` |
| Database | `textbook_documents` migration; `page_offset` backfill |
| Operations | Compressed delivery copies uploaded to Storage; clean copies replacing watermarked ones; Geography Grade 11 offset sidecar and ingestion (D20) |
| Dependencies | Phases 0–1; D19, D20 |
| Tests | Printed↔PDF page conversion on every book (a sample of chunk quotes is found by `pdftotext` on the converted page); selection not found in the page's chunks → page-image path; another student's progress or bookmarks → 404; signed URL expires; the eval suite run on context-anchored questions |
| Acceptance | For a 100-question sample, citations land on the page containing the quote ≥ 95%; context-anchored answers score at least as well as `/explain` on the eval metrics; a 150 MB book opens on a throttled 3G profile by loading only the viewed pages |
| Risks | Storage size and cost; vision explanations being weaker |

W2 (Flutter reader) is part of Phase 5. W3 (highlights, notes, reading history) follows W2, so the
text-based anchoring is tested on both renderers at once.

### Phase 5 — Flutter mobile app (Priority 5)

| | |
|---|---|
| Objective | Android app (iOS-capable) at feature parity with the PWA's student features |
| Features | §9.3 backend prerequisites first; Flutter app with generated Dart client; math rendering with PNG fallback; offline reading of fetched content; push notifications; study workspace W2 (pdfrx reader, Ask ESH bottom sheet); Play Store release; then the PWA's install features removed |
| Files | New `mobile/` directory; small backend changes listed in §9.3 |
| Database | `refresh_tokens` |
| Dependencies | Phase 3; D8 |
| Tests | Flutter widget tests per screen; integration tests against a local backend; LaTeX rendering corpus test (every stored explanation renders or falls back); test on a low-end Android device |
| Acceptance | Parity checklist of PWA student features passes on a physical low-end device; crash-free sessions ≥ 99% in a closed beta |
| Risks | Largest phase; maths rendering coverage |

### Phase 6 — Freshman track (Priority 6)

| | |
|---|---|
| Objective | Freshmen get course materials, past university exams, practice, AI help and mocks |
| Features | Course catalogue; course-keyed ingestion; university papers with new item types; track dashboard |
| Dependencies | Phases 1–5; course list and material sourcing; licensing |
| Acceptance | One institution's common courses fully loaded and passing the same eval suite as Grade 12 |

### Future — UAT

Only the readiness items in §11. Starts after D9 is answered.

---

## 14. Testing and acceptance criteria (cross-cutting)

| Area | Tests |
|---|---|
| AI/RAG | Eval suites in §5.4, run before and after every Phase 1 sub-step; unit tests for every label rule; regression set of every reported bad answer added as it is found |
| Exam management | Extraction numbering and missing-item detection; key-file parsing; backfill mapping; availability rule; review log; completeness; scoring |
| Student | Registration per track; enrollment change; isolation matrix; session timing and submission; progress |
| Applications | Web: Playwright smoke (`frontend/smoke_test.mjs` exists) extended per screen; Flutter: widget + integration tests; contract tests that the generated clients compile against the current OpenAPI schema |
| Migrations | Upgrade/downgrade/upgrade on a production copy with row-count checks |

Hallucination is never reported as "eliminated". Reports state measured rates on named datasets.

---

## 15. Risks and decisions requiring your approval

| # | Decision | My recommendation |
|---|---|---|
| D1 | ~~Keep the 78 cross-check-approved questions visible?~~ **Answered 2026-12-10: no human review exists; AI-answered questions publish directly in every mode** (D4 the same). Effort goes into stronger AI answering instead | — |
| D2 | ~~Who produced the `manual` answers?~~ **Answered:** AI | See D18 |
| D3 | ~~Where did the 2005–2010 keys come from?~~ **Answered:** shipped with the papers | They stay `official_key` and become the gold evaluation set |
| D4 | May questions with only AI answers be shown to students, and in which modes? | Yes in practice mode with the provenance label; no in timed mocks, scoring for readiness, and leaderboards |
| D5 | Approve the multi-dimension review model (§6.1), including dropping `review_status` after a week | Approve |
| D6 | Keep `esslce_*` table names or rename | Keep |
| D7 | Do Grade 9–11 users belong to a "Secondary (Grades 9–12)" track with ESSLCE prep inside it, or is the track strictly Grade 12? | One `secondary` track; ESSLCE features shown from Grade 11 |
| D8 | ~~Why leave the PWA?~~ **Answered:** Play Store distribution; full desktop experience on web | Flutter Android app + React web app with a desktop layout |
| D9 | ~~What is UAT?~~ **Answered:** AAU, AASTU and ASTU admission exams | Section 11; sample papers needed |
| D10 | ~~Separate local development database~~ **Done 2026-12-09** | — |
| D11 | ~~Store students' questions?~~ **Answered: no.** Only content-free metrics are kept | See D21 for the two places that already store question text |
| D12 | Licence for distributing model/mock/pilot and university papers | Confirm per source before publication |
| D13 | ~~Visible change to answers~~ **Answered 2026-12-10:** the answer must agree with the textbook; the AI may elaborate around it. Exam explanations may elaborate from the stored key | Built: the verifier fails any claim in the textbook part that the retrieved chunks don't support (the retry moves it under "Explained further"); past-paper hits in `/exam/solve` get the existing cached, key-anchored `/elaborate` |
| D14 | Backfill a `track` key onto 26,239 textbook vector rows (metadata only, no re-embedding) | Approve |
| D15 | Partial papers shown as "practice set: N of M" and blocked from timed mode | Approve |
| D16 | ~~`/v1/exam/solve` solves any question~~ **Approved and built 2026-12-10** | Past-paper questions get the stored answer plus "Explain more"; any other question runs the workflow in `tutor` mode (textbook idea, how to approach it, a similar worked example, a self-check), and the verifier fails a draft that gives the student's own final answer or picks an option. `/v1/explain` still answers fully |
| D17 | Remove the unused ad-hoc document-upload path (`retriever/builder.py: build_hybrid_retriever`, `document_processor/`, the Gradio `app.py`), which is not served in production | Remove |
| D18 | ~~Relabel the AI answers?~~ **Answered: no; students are not told an answer is AI-produced.** | Origin stays internal; AI answers are re-verified in Phase 0 and never called "official" or "verified" |
| D19 | Explanations of formulas and diagrams come from the page image through a vision model, which cannot be quote-verified, so they get a weaker label | Approve, with the label "explained from the page image, not checked against text" |
| D21 | **Done 2026-12-09:** `exam_question_submissions` dropped (migration `e1f2a3b4c5d6`; the route no longer writes it). Original question: two existing features already store student question text: `exam_question_submissions` (every `/v1/exam/solve` request, with the student's id; 0 rows today) and the shared solve cache `exam_questions` (question text, no student id; 0 rows) | Stop writing `exam_question_submissions` and drop the table. Keep the cache, since it stores no identity and is what makes repeated questions free |
| D20 | Textbook PDFs: compressed copies for delivery (six files are 117–173 MB), and replacement of locally held copies that carry a third-party website watermark with clean Ministry of Education copies | Approve both |

Other risks: free-tier rate limits (Groq 8,000 tokens/min) cap how much verification each answer can
afford; one uvicorn worker on Railway limits concurrency during evaluations; Geography Grade 11 is still
not ingested.

---

## 16. Study workspace: PDF reader with the AI alongside

### 16.1 Is it possible with the current textbook ingestion? (measured)

| Requirement | Current state | Verdict |
|---|---|---|
| Text selection and in-PDF search | All 40 served textbook PDFs have a real text layer (checked with `pdftotext` on each) | Works |
| Jump from an AI citation to the right page | Every chunk has `page_start`/`page_end` (0 of 26,239 missing) and a unit (1 missing). Pages are stored as **printed** page numbers, computed as PDF page − offset. The offset is not saved in the database. | Works once `textbooks.page_offset` is stored. It is backfilled from the same offset detection ingestion used, which reads only the text layer: no re-extraction, no re-embedding |
| Answers grounded in the page being read | Chunks are tied to pages, so "the chunks on this page" is an exact database query | Works, and is easier to ground than today's free-form questions (16.4) |
| Prose subjects (biology, history, geography, economics, English, chemistry text) | Chunk text is clean; no replacement characters or `(cid:)` codes in any subject | Works |
| Formulas in maths and physics | **The source PDFs' own text layer is damaged.** Subscripts are lost (`KE₁ + PE₁` reads as `KE, + PE,` straight from `pdftotext`), θ reads as `8`, and tables are flattened into noise. A narrow pattern finds this in at least 3% of maths and physics chunks; the real rate is higher. Text the student selects carries the same damage | **Limited.** "Explain this formula" must send an image of the page region to the vision model (Gemini, already used by `llm/vision.py`), not the selected text |
| Diagrams | 28% of physics, 22% of biology and 17% of maths chunks mention a figure whose content is not in the text | **Limited**, same remedy: vision on the page image, weaker label (D19) |
| Delivery to phones | Six PDFs are 117–173 MB (Biology 10, 11 and 12; Maths 11 and 12; Physics 11; English 11). The 40 files total ≈1.26 GB | Needs one compressed delivery copy per book (images downsampled, linearized so the reader can fetch page by page with HTTP range requests). Check the total against your Supabase Storage plan limit (the free tier is small) |
| Geography Grade 11 | The PDF exists but was never ingested (offset detection failed) | The reader can show it, but the AI has nothing to ground on until a `page_offset` sidecar is written and the book is ingested |
| Licensing | Some local copies carry a third-party website watermark ("Ethiofetena.com") | Replace with clean Ministry of Education copies before serving inside the app (D20) |

**Conclusion:** the ingestion supports this feature for reading, search, navigation and prose
explanation. Formulas and diagrams need the page image, not the extracted text. No textbook needs
re-extraction.

### 16.2 Does it add value without much complexity?

**Value: high.** Reading the textbook is the core study activity, and today the app has no way to do it.
It also **improves reliability**: a question asked from page 142 of Chemistry Grade 11 has a known book,
page and passage. Retrieval can start from the exact chunks on that page instead of searching the
whole subject. The most common failure in section 3.1 (R6/R7: weak or wrong retrieval) mostly
disappears for these questions.

**Complexity: moderate if scoped, high if everything is built at once.** Most of the listed learning
actions already exist as features and only need a button that opens them:

| Learning action | Existing feature it reuses | New work |
|---|---|---|
| Explain this passage / simpler / example / step by step | The Phase 1 grounded pipeline, with a `style` parameter | Prompt variants |
| Summarize this page / section | Same pipeline; evidence = the page's chunks | Small |
| Create revision notes | Study notes per unit (`notes/store.py`, already quote-verified and cached) | Open the unit's existing notes; no new generation |
| Generate practice questions | Unit practice (`QuizQuestion`, generator being reworked now) and ESSLCE questions linked to the unit | Open practice for the unit |
| Explain this diagram | `llm/vision.py` | Page-region image capture on the client; new prompt |
| Follow-up question | The chat check from Phase 1e | Small |
| Check understanding | One approved question from the same unit after an explanation | Small |

The costly parts are **highlights and notes that survive across two different PDF renderers** (pdf.js on
web, PDFium on Flutter compute slightly different text positions) and **offline PDFs on phones**.
Highlights are anchored by text, not by coordinates: page + the highlighted text + a few words before
and after, which each renderer finds again in its own text layer. Offline is deferred.

Recommended scope:

| Stage | Contents | Complexity |
|---|---|---|
| **W1: web MVP** | Library (the student's books), reader (pages, zoom, search, selection), AI panel with the fixed actions, reading progress, citations that jump to the page, bookmarks | Moderate |
| **W2: mobile** | The same in Flutter, with the AI as a bottom sheet that keeps the reading position | Moderate (inside the Flutter phase) |
| **W3: annotations** | Highlights, personal notes | Moderate |
| Later | Teacher guides and other resources, offline books on phones | — |

### 16.3 User interface

**Desktop/web (React):** three areas. A collapsible table of contents on the left (units and sections,
from the chunk metadata). The PDF in the middle. The AI panel on the right, with a draggable divider
whose width is remembered. Selecting text shows a small menu: Explain · Simpler · Example · Step by step ·
Ask…. A toolbar holds page number and jump, zoom, search, bookmark and the current unit name. An AI
answer shows "From your textbook" and "Explanation" sections (Phase 1), and each citation is a link
that scrolls the PDF to the cited page and highlights the quoted sentence by searching for it on that page.

**Mobile (Flutter):** the PDF fills the screen. A floating "Ask ESH" button and the same selection menu
open a bottom sheet at half height, which can be dragged to full height. Closing it returns to the same
page and scroll offset, because the sheet is drawn over the reader and the reader is never rebuilt.
Citations in the sheet scroll the reader underneath.

### 16.4 Architecture and API

The reader loads the PDF directly from Storage through a short-lived signed URL. The backend never
streams PDF bytes. Each AI request carries the reading context, and the server decides what counts as
evidence:

1. The client sends `{textbook_id, pdf_page, selection?, action, question?, history?}`.
2. The server converts `pdf_page` to the printed page with the stored offset and loads that page's
   chunks (exact query), then the neighbouring pages' chunks, then the normal search from Phase 1
   within the book, then across lower grades.
3. **The selection is never evidence.** It is used as the search text, and the server checks it really
   comes from the book by finding it in the page's chunks with `quote_in_passage`. When found, that chunk
   is the anchor evidence. When not found (damaged maths text, or text from a figure), the request
   switches to the page-image path with the weaker label.
4. The answer goes through the same stages 3–7 as `/explain`: claims, quote gate, entailment check,
   label, trace. Citations return `textbook_id` + `pdf_page` so the client can jump.

| Endpoint | Purpose |
|---|---|
| `GET /v1/library` | Books available to the student, filtered by their track, grade and stream |
| `GET /v1/library/{textbook_id}` | Title, page count, page offset, table of contents with PDF pages, a signed URL for the PDF |
| `POST /v1/study/ask` | Server-sent events; the context above in, the Phase 1 answer shape out |
| `GET/PUT /v1/me/library/{textbook_id}/progress` | Last page, pages read |
| `GET/POST/DELETE /v1/me/library/{textbook_id}/bookmarks` | W1 |
| `GET/POST/PATCH/DELETE /v1/me/library/{textbook_id}/highlights` | W3, highlights and notes together |

### 16.5 Data model

Reuse the `textbooks` table as the document table instead of adding a `documents` table. Its UUIDs are
already the ids every chunk, vector and citation refers to, so no id mapping is needed. New columns:
`page_offset`, `page_count`, `delivery_path` (the compressed copy in Storage), `kind` (`textbook`, and
later `teacher_guide`, `resource`), `track_code`, `publication` (`draft`, `published`, `withdrawn`).
Exam papers stay in the exam tables with their page photos.

| New table | Columns |
|---|---|
| `reading_progress` | `user_id`, `textbook_id`, `last_pdf_page`, `pages_read` (JSON list), `updated_at`; key (`user_id`, `textbook_id`) |
| `bookmarks` | `id`, `user_id`, `textbook_id`, `pdf_page`, `label`, `created_at` |
| `highlights` (W3) | `id`, `user_id`, `textbook_id`, `pdf_page`, `quote`, `prefix`, `suffix`, `color`, `note`, `created_at`; a note with no `quote` is a page note |

Questions asked while reading are not stored (D11), so the "questions I asked" history is dropped from
W3. Study sessions are derived from reading-progress timestamps, not stored.
Every per-student row has a `user_id` foreign key with delete-on-account-deletion. Every query filters on
the current user, and tests assert that another student's ids return 404.

### 16.6 Flutter and web PDF rendering

| Library | Licence | Fit |
|---|---|---|
| **pdf.js** (web, via `pdfjs-dist`) | Apache-2.0 | Recommended for web: the reference renderer, with text layer, search and range loading |
| **pdfrx** (Flutter; Android, iOS, web, desktop; built on PDFium) | MIT | Recommended for Flutter: text selection, search, actively maintained |
| Syncfusion `flutter_pdfviewer` | Commercial (free community licence only under revenue and team-size limits) | Most built-in features (annotations), but a licence dependency |
| `flutter_pdfview` | MIT | No reliable text selection: rejected |

### 16.7 Dependencies

Phase 0 (traces) → Phase 1 (labelled pipeline; `/study/ask` is a new entry point into it) → W1 on web.
W1 uses today's grade/stream filtering and moves to `content_scope` with every other route in Phase 3.
W2 is part of the Flutter phase. The D20 PDF work (compression, clean copies, `page_offset` backfill) can
start immediately; it is operations work, not code.

---

## 17. Educational policy and content restrictions

ESH teaches; it does not complete assignments. Mechanisms that enforce this:

| Policy | Mechanism | Current state |
|---|---|---|
| No student uploads | No upload endpoint exists in the served API. The unused upload path in `retriever/builder.py`, `document_processor/` and the Gradio `app.py` is removed (D17) | Already true in production; dead code remains |
| Only managed materials | Books and papers have a `publication` status. Only users with a new `content_manager` role (beside `is_admin`) can publish | Missing |
| Hints before full solutions | The answer pipeline takes `mode`: `hint`, `explain` or `full_solution`. On a practice or exam question the student has not answered yet, only `hint` is offered (steps without the final option). After they answer, the full worked solution is shown, which matches today's flow | Partly true already: explanations appear after answering |
| No homework solving | `/v1/exam/solve` currently solves any typed or photographed question. Proposed: a question matched in the exam bank gets its stored answer and explanation. Any other question gets hint-first tutoring grounded in the textbook (the concept, the method, a similar worked example), never a bare final answer (D16) | **Conflicts with the policy today** |
| Grounding | Phase 1's pipeline and labels | Phase 1 |
| Adapt to the student | Grade, track and subject are passed into retrieval (already) and into the prompt (new) | Partial |
| Check understanding | After an explanation, offer one approved question from the same unit | Missing; small |

---

## 18. Executive summary

1. **Improve first:** re-verify the 2,085 AI answers students currently see, through the existing
   quote/code gate and the second-model check, and stop showing any answer that fails. Then the
   evaluation set with a baseline, then the `/explain` and `/exam/solve` pipeline. The
   single largest cause of unsupported answers is that the verifier is told to accept any claim it
   believes is true, and that answers failing verification are still shown.
2. **Reuse:** the textbook and exam data and their embeddings (no re-extraction or re-embedding), the
   quote-must-exist gate and code-execution gate already used for exam solving, elaborations and study
   notes, the cross-model solve, the citation join, the extraction pipeline, the React web app, the bot,
   payments and engagement features.
3. **Redesign:** the `/explain` answer format (structured claims with rule-computed labels), the exam
   item status model (separate content/answer/explanation/figure/publication decisions with a review log
   and honest answer provenance), and user track/enrollment data.
4. **Do not build yet:** the UAT student experience (sample papers needed), Flutter Web, AI grading of
   written answers, a table rename, offline books on phones, and the Flutter app until the track model
   (Phase 3) is in place. The study workspace starts on web (W1) after Phase 1.
5. **First concrete task:** the re-verification run on the local database copy (done 2026-12-09), with a
   report of how many of the 2,085 AI answers agree, disagree or cannot be gated, before anything changes
   in production. Then the evaluation harness on the 2005–2010 keyed questions and its baseline.

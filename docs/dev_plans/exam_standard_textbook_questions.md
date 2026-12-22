# Exam-standard textbook questions

## Goal

Textbook practice questions should test what a student must be able to do in the national exam (ESSLCE), not
only what they can recall. In Mathematics, Physics and Chemistry that means calculation and problem questions.
In every subject it means questions at the standard and in the style of the national exam.

## Why the current questions are theoretical and easy

The 3,463 questions in production (grades 9–12, made on 2026-12-22) came out this way by design:

1. **The writer instructions forbid calculations.** WRITER.md and `GENERATE_PROMPT` in
   `backend/practice/generator.py` say "Do NOT ask for calculations" and ask for definitions, relationships
   and causes.
2. **The checking rule favours recall.** A question is accepted only if the blind checker can settle it from
   the passage text, and its `supporting_quote` must be copied from the passage. The answer to a calculation is
   never printed in the textbook, so this pushes writers toward questions whose answer is a sentence on the
   page.
3. **Writers skipped worked examples.** Pages that are mostly worked calculations were left out as "not lesson
   text". In Mathematics and Physics these are the pages that problems should come from.
4. **One passage per question.** Each question sees one page (about 1,500 characters). National exam problems
   often combine two ideas from the same unit.

## What changes

### Two kinds of question

| Kind | What it asks | How it is grounded | How the answer is checked |
|---|---|---|---|
| **concept** (today's kind) | a definition, cause, comparison or reasoning step stated in the lesson | `supporting_quote` copied from the passage gives the answer | the blind checker settles it from the passage |
| **problem** (new) | a calculation or an application of a formula, law or rule to new numbers or a new situation | `supporting_quote` copied from the passage is the formula, law or definition the problem applies; it does not give the answer | the writer's sympy `verification_code` is run, and the blind checker solves it again without the key |

Students see the worked solution (in LaTeX, rendered by the existing `MathText` component on web and app) as
the explanation of a problem question.

### Checking a problem question (two independent checks, both required)

1. **Code check, in the screen step.** The writer supplies `verification_code`: a short Python script using only
   sympy, math and fractions that computes the answer and prints it. The screen step runs it with the exam
   pipeline's sandbox (separate process, allowlisted imports, CPU and memory limits, no environment) and
   requires that the printed result matches the keyed option and no other option.
2. **Blind solve, in the checker step.** The checker agent sees the question, the options and the passage, but
   not the key, the solution or the code. It writes its own working and picks an option. The import refuses
   the question if the checker's option differs from the key, or if the checker gives -1.

A question that passes both checks still carries an AI-derived answer. It is never labelled official or
verified, as with every other AI answer in the app.

### Difficulty that matches the national exam

- **Style examples from real exams.** Each writer gets 4–6 real ESSLCE questions from the same subject (from the
  `esslce_questions` table, through `backend/exams/`) as examples of the standard. Only the question text and
  options are shown, never their answers, because 2013 EC and later answers are AI-derived. Writers must not
  copy or paraphrase them.
- **A required mix per book.** In Mathematics, Physics and Chemistry at least 2 of every 3 questions are
  problem questions, and at least half are multi-step. In the other subjects, at least half of the questions
  apply an idea to a situation (a case, a data table, a map description, a scenario) rather than restate a
  sentence.
- **The checker labels each question's level.** The checker tags every question `recall`, `one_step` or
  `multi_step` while it answers. The import refuses a book whose share of `recall` questions is above the
  limit, because writers drift toward easy questions when nothing checks it.
- **Unit-level context for problems.** Problem questions are written from a window of 2–3 consecutive passages
  from the same unit, so a problem can combine two ideas the way exam questions do.

### Shared code (one calculation check, two callers)

`run_verification_code`, `_code_is_safe` and `_results_match` now live in `backend/exams/store.py`, and
`backend/explanations/wrong_choice.py` imports them from there. Textbook questions are a separate system
(`QuizQuestion`, see the system-boundaries rule), so they must not import from `exams/store.py`. The plan moves
these three functions to a new shared module, `backend/calc_check.py`, and migrates both existing callers to it
in the same change. Only the calculation check moves. The two question systems stay separate.

### Data

`QuizQuestion` gains two columns:

- `kind`: `concept` or `problem`.
- `verification_code`: the code that was run, kept so that any answer can be checked again later.

This is an additive migration, so no data is lost. The existing 3,463 questions become `kind = concept`.

## Alternatives considered

1. **Only change the writer instructions ("make harder questions, include calculations").**
   - Pros: no code change, fastest.
   - Cons: the blind checker and the quote rule would still reject or water down calculation questions. There
     would also be no check on arithmetic, and agents make arithmetic mistakes. Rejected: it gives wrong keys
     or no change.
2. **Problem questions checked by the blind checker only, with no code check.**
   - Pros: simpler; no sandbox in the textbook pipeline.
   - Cons: two agents can make the same arithmetic slip, and answer keys for calculations then go wrong without
     anyone noticing. The sandbox already exists. Rejected.
3. **Code check only, with no blind solve.**
   - Pros: cheaper (no checker agent for problem questions).
   - Cons: the code proves the arithmetic, not that the question is well posed. For example, it cannot catch a
     question whose wording allows two answers, or a wrong formula applied consistently in both the solution
     and the code. Rejected.
4. **Copy real ESSLCE questions into the textbook bank.**
   - Pros: guaranteed exam standard.
   - Cons: they already exist in the Exams tab. Most of them (2013 EC and later) have AI answers, and mixing them
     breaks the boundary between the two systems. Rejected. They are used only as style examples.
5. **Retire the existing easy questions and replace them.**
   - Pros: the bank becomes uniformly exam-standard.
   - Cons: deletes working content. Concept questions are still useful for a first pass through a unit.
     Not chosen by default (see the open decisions).

## Rollout

1. Move the calculation check to `backend/calc_check.py` and migrate its two callers; tests.
2. Migration: add `kind` and `verification_code` to `quiz_questions`.
3. `agent_questions.py`:
   - `export` gives problem-capable books unit windows and the ESSLCE style examples.
   - `screen` runs the code check.
   - `import` enforces the mix and difficulty limits and stores `kind` and `verification_code`.
   - New WRITER.md and CHECKER.md texts for problem questions.
4. **Pilot:** Grade 12 Mathematics, Physics and Chemistry. The user reviews a sample of about 20 questions per
   subject before anything else runs.
5. Scale to grades 9–11 in those three subjects, then to the application-style questions in the other subjects.
6. Production import after a read-only trial, as before.

## Decisions (user, 2026-12-22)

- **Existing questions:** keep all existing questions as `concept` questions. Nothing is retired.
- **In the app:** practice sessions mix both kinds, weighted toward problem questions. No new app build is needed.
- **Scope:** Mathematics, Physics and Chemistry first. Pilot on Grade 12, the user reviews a sample, then grades
  9–11, then application-style questions in the other subjects.

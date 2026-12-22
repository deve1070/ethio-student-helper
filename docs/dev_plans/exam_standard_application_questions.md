# Exam-standard application questions for non-calculation subjects

Status: approved 2026-12-22; decisions recorded at the end of this file.
Follows [exam_standard_textbook_questions.md](exam_standard_textbook_questions.md), which added verified calculation
problems for Mathematics, Physics and Chemistry. This plan covers the subjects where a question cannot be checked by
running code: Biology, Geography, Economics, History first; English, Citizenship, Agriculture and IT later.

## The problem

The textbook practice bank (table `quiz_questions`, model `QuizQuestion`) holds 3,463 "concept" questions written from
textbook passages. The blind checker labels each question's level ("recall", "one_step", "multi_step"), and the
level sets the stored difficulty. In every subject about a third are recall, meaning the student only has to find a
sentence in the textbook:

| Subject   | easy (recall) | medium | hard |
|-----------|---------------|--------|------|
| Biology   | 115           | 112    | 65   |
| Geography | 135           | 125    | 80   |
| Economics | 155           | 147    | 103  |
| History   | 147           | 152    | 108  |

The national exam (ESSLCE, the papers in `backend/exams/`) asks something else. A rough count over the stored
national papers shows that a large part of each paper asks the student to apply or judge what they learned, not
repeat it:

- **Judging statements.** "Which of the following is correct about the Great Economic Depression…?" This is 25% of
  History and 21% of Economics questions.
- **Cause and effect.** "Why was the Third Phase of the Atlantic slave trade known as free trade?" "What will happen
  to the reaction if you add an inhibitor to an allosteric enzyme?"
- **Scenarios.** "If you are a member of an Environmental Protection Club, how would you ensure good governance of
  natural resources?" "What kind of natural selection is at work where individuals at both extremes survive
  better?" This is 10% of Biology.
- **Small calculations** in Economics (labour-force participation rate) and Geography (infant mortality rate).

## Approach

The approach reuses the agent pipeline that made the problem questions, with a new question kind.

1. **A third kind, "application".** `quiz_questions.kind` today is "concept" or "problem". The new value
   "application" means a question that makes the student use a fact, principle or process from the passage in a
   situation the passage does not describe word for word. There are four forms, taken from the exam:
   - a scenario to classify or predict;
   - a cause or consequence to identify;
   - statements to judge;
   - a comparison of two things the passage describes separately.

   The one column change is widening the check constraint `ck_quiz_kind` to allow the new value. The migration is
   additive and keeps all existing rows.
2. **Writer rules.** A new `APPLICATION_PROMPT` in `backend/practice/generator.py` sits next to `GENERATE_PROMPT`
   and `PROBLEM_PROMPT`. The writer sees 8 real national exam questions of the subject, the same `exam_examples`
   used for problems, but without the "stem contains a digit" filter that only suits calculations. It is told:
   - never to ask for a definition or a sentence that can be found by searching the passage;
   - to build distractors from specific misconceptions;
   - to keep `supporting_quote` as the passage sentence stating the principle the question applies.

   A question whose answer depends on knowledge outside the passage is still refused, exactly as for concept
   questions.
3. **Checking.** There is no code to run, so correctness rests on the same blind checker as concept questions. The
   checker sees the passage and the question without the key, writes its working, and must pick the keyed option.
   Two checks are added:
   - **Recall cap.** A run is refused if more than 20% of its questions are labelled "recall", the rule already used
     for problem runs (`too_easy_reason`), extended from the kind "problem" to "application".
   - **Copy check.** A question is dropped when its stem shares a long run of words with the passage, because such
     a stem can be answered by finding the sentence. The test is the share of the stem's 5-word sequences found in
     the passage: "copied" means more than half of them.
4. **Serving.** Practice today interleaves kinds with the pattern ("problem", "problem", "concept"). That pattern
   becomes ("exam-standard", "exam-standard", "concept"), where "exam-standard" is the group of kinds "problem" and
   "application". Mathematics, Physics and Chemistry keep serving problems. The other subjects serve two application
   questions per concept question. A subject with no questions of one group falls back to the other, as it does now.
5. **Rollout.** As before:
   - a Grade 12 pilot for Biology, Geography, Economics and History;
   - a review file for the user;
   - after approval, Grades 9–11 and the production import (read-only trial first, then the real import).

## Alternatives considered

| Option | For | Against |
|--------|-----|---------|
| **New kind "application"** (chosen) | Practice can show harder questions first. Reports can count them. The recall cap applies only where it should. | One small migration and one more prompt. |
| **Harder concept runs, same kind** | No migration. | New questions cannot be told apart from the old easy ones, so sessions keep serving one recall question in three. Also, the recall cap would have to be applied to all concept runs, including old ones being re-imported. |
| **Retire the recall questions** | Every question served is harder. | You decided to keep all existing questions. Recall questions still help a student who is starting a unit. |
| **Generate from past exam questions instead of textbook passages** | Closest to the exam style. | It mixes the exams system with the practice bank, which are kept apart. 2013 EC and later exam answers are AI-solved and must not be presented as official. Questions would no longer cite a textbook passage. |
| **Model path (Groq/Gemini) instead of agents** | Runs unattended. | Earlier runs were slow and made questions from contents pages. The agent path is proven on 4,358 questions. |

## English and the subjects without national papers

- **English** papers are mostly dialogue completion, grammar in context and questions on research and writing
  sections. These do not come from textbook passages the way Biology or History questions do. English needs its own
  short design (writer rules modelled on those question types), so it is left out of this round.
- **Citizenship, Agriculture and IT** have no stored national papers, so there are no exam examples to set the
  standard. They can use the same application rules without examples, after the four main subjects.

## Decisions (the user, 2026-12-22)

1. A new kind "application".
2. This round: Biology, Geography, Economics and History. Grade 12 pilot first, reviewed by the user.
3. Serving: two application questions per concept question, the same as problems.

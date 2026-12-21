# Separate sections for ESSLCE, model and pilot exams

## Goal

The user (2026-12-21): national ESSLCE exams, model exams and pilot exams must not be mixed; each gets its own
section in the app. Today one "ESSLCE" section lists subjects across all three kinds, and practice, unit/skill
practice, the diagnostic and progress all draw from the three kinds together; only the full-paper list separates
them (tabs on the papers page).

## Terms

- exam kind: `esslce_papers.exam_kind`, one of `national` (the EAES ESSLCE sitting), `model` (a mock exam set by an
  education bureau or school), `pilot` (the EAES trial exam before the national sitting).
- section: the part of the app that serves exactly one exam kind. Section names shown to students: "ESSLCE exams",
  "Model exams", "Pilot exams".

## Chosen approach

Every exam-bank read that picks questions for a student takes one required exam kind and only ever touches papers of
that kind:

- API (`api/routes_esslce.py`): a required `kind` on `GET /subjects`, `/papers`, `/units`, `/skills`, `/progress`,
  `/mistakes`, `/review-count`, and on the bodies of `POST /next` and `/diagnostic`. `/next` with a `paper_id`
  rejects a paper of another kind. Store helpers (`diagnostic_questions`, `student_progress`, `review_due_ids`) take
  the kind the same way `eligible_units` / `eligible_skill_strands` already take `exam_kinds`.
- Web: routes move from `/esslce/...` to `/exams/:kind/...`; the sidebar gets three entries; the pages read the kind
  from the route and pass it to every call. The papers page drops its kind tabs (the section already chose). Progress
  and Mistakes get "ESSLCE / Model / Pilot" in their source switch next to "Practice". The dashboard's review card and
  the study-plan tasks link into the section the item belongs to (study-plan tasks are national: the plan prepares
  for the national exam).
- Mobile (Flutter): same routes and the same three entries on the home screen.
- Telegram bot: its exam menu asks for the section first, then the subject.

Unchanged, by earlier decisions: readiness and exam-frequency statistics use national papers only; the daily
challenge and mass challenge keep drawing on every kind (user decision 2026-12-12).

## Alternatives considered

1. **Keep one section, add a kind filter inside it (tabs on every page).** Smallest change, but a student moves
   between kinds inside one flow and practice defaults would still need a kind; it does not give each kind "its own
   section" as asked.
2. **Make `kind` optional, defaulting to all kinds (or to national).** Keeps old clients working without change,
   but leaves the mixed path alive for any caller that forgets the parameter, which is the behavior the user asked to
   remove. All callers (web, mobile, bot) are migrated in the same change instead. The installed mobile tester build
   needs the next build.
3. **Separate tables or separate API routers per kind.** Duplicates the whole selection, grading and progress code
   three times for no gain: the kinds share every rule except which papers count.

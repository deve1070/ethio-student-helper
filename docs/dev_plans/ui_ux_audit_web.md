# Web app UI/UX audit: low-tech student focus

Scope: `frontend/src` (React + Vite + Tailwind), every student-facing screen. Audited from code on 2026-12-22.
Line numbers refer to the files as committed at `aa4b717`. `EsslceSession.tsx` and `QuestionNavigator.tsx` are being
changed right now by the exam-layout work, so findings there skip the question/grid layout and cover only behaviour
and wording around it.

The target user: a Grade 9-12 student on a cheap Android phone (360px wide screen), slow or costly mobile data,
English as a second language, little experience with apps.

Priority key: **High** = blocks or misleads a first-time student; **Medium** = slows them down or causes doubt;
**Low** = polish.

---

## Summary: the five most important problems

1. **No obvious "start practising" path, and two different things are both called "Practice".** Home has no main
   button. The bottom tab "Practice" opens textbook questions; Exams → section → subject → "Practice" opens past
   exam questions. Reaching a past-exam question takes 4 taps through 3 lists and a menu of 5 options with words
   like "Diagnostic test", "unit" and "pooled". (Dashboard.tsx, AppShell.tsx, EsslceModePicker.tsx)
2. **Tap targets and text are too small across the app.** Shared `Button` sizes are 40px (`md`) and 32px (`sm`).
   Every page's "← Back" link is about 20px tall. The study-plan tick circle is 24px. The bottom tab labels are
   11px in light grey (`zinc-400`, about 2.6:1 contrast, below the 4.5:1 minimum). Many hints are 12px
   (`text-xs`). The fix belongs in the shared primitives (`Button.tsx`, a new shared back link, `AppShell.tsx`),
   not page by page.
3. **Dead ends and lost work.** The header has no back button, so students depend on the small in-page links.
   Leaving a mock exam half-way (back link, tab bar) throws away every answer with no warning. The results page
   lists "Item 12 ✗" but never shows the question or the right answer. Several empty states say what is missing
   but give no button to fix it ("Set up your profile..." on Home; "No results yet" on Ranks). One empty state is
   wrong: Mistakes tells a student who has answered nothing that "everything you've answered recently is correct".
4. **Jargon and English-only abbreviations everywhere.** "ESSLCE", "EAES", "NEAEA", "Pilot exams", "Diagnostic
   test", "unit", "skill", "Topic mastery", "mass practice", "free previews", "elaborations", "Curriculum
   coverage", "Not quite". A full wording table is at the end of this report.
5. **Connecting Telegram and paying are hard, and failures can show an empty red box.** Linking the bot means
   typing `/login your@email.com yourpassword` into a Telegram chat by hand. The web app never says that linking
   the bot starts a **7-day free trial** (`backend/growth/trial.py`, `TRIAL_DAYS = 7`). The payment page has no
   numbered steps, no copy buttons, no account holder name, and does not say where the "Transaction ID" is on a
   receipt. Error handling (`lib/apiAuth.ts`, `lib/api.ts`) shows an **empty** red banner when the server sends
   no JSON body over HTTP/2 (rate limit 429, proxy 502/504), and a vague "Something went wrong" for every
   validation error (422).

---

## 1. Shared components and navigation

### 1.1 Button sizes below 44px: High
`components/ui/Button.tsx:23-27`: `sm` is `h-8` (32px) and `md` is `h-10` (40px). Most page actions use them:
"Start" on Mixed practice, "Previous"/"Next" in the exam, "Explain more", "Ask about this", "Try a similar
question", "Install", "Log out".
- Student experience: thumbs miss the button or hit the one next to it, especially "Previous"/"Next".
- Change: `sm` → `h-11 px-4 text-[15px]`, `md` → `h-12 px-5 text-base`, `lg` → `h-14 px-6 text-base`. Keep the
  names and migrate all callers; do not add a fourth "touch" size.

### 1.2 Back links are about 20px tall and use a different label on every page: High
Every sub-page draws its own back link: `text-sm`, 16px icon, no padding, so the tap area is about 20px. Examples:
`PracticeUnits.tsx:29-34` ("Subjects"), `PracticeSession.tsx:75-80` (subject name), `EsslceModePicker.tsx:28-33`
("Subjects"), `EsslcePapers.tsx:25-30` ("Back"), `EsslceUnits.tsx:42-47` (subject name), `EsslceSummary.tsx:42-47`,
`NotesUnits.tsx:25-30`, `NotesDetail.tsx:112-117`, `StudyPlanPage.tsx:51-56` ("Dashboard"), `BuyPage.tsx:78-83`,
`DeleteAccountPage.tsx:44-46`. `EsslceSubjects.tsx:30-35` hides it on desktop only.
- Student experience: hard to hit. On the Ask, Progress, Mistakes and Leaderboard pages there is no back link at
  all; on Android, students who do not know the system back gesture have nowhere obvious to go.
- Change: put one back button in the `AppShell` header (`AppShell.tsx:122-125`), left of the title, 44×44px,
  shown on every route deeper than a tab root (`/`, `/practice`, `/exams`, `/leaderboard`, `/profile`). Give it a
  visible label "Back". Each page passes its parent path (route `handle` or a small context). Then delete the 11
  per-page back links. If a page wants a different label, the header shows "Back to <parent>".

### 1.3 Bottom tab bar labels are small and low contrast: High
`AppShell.tsx:157-158`: labels `text-[11px]`, inactive colour `text-zinc-400` on white.
- Student experience: grey 11px words are hard to read in sunlight on a cheap screen.
- Change: `text-xs` (12px) minimum, `font-semibold` for the active tab, inactive colour `text-zinc-600`.

### 1.4 The tab "Ranks" uses one of five places for a Telegram-only feature: Medium
`AppShell.tsx:16`. The leaderboard counts only the daily practice in the Telegram group. Nothing a student does in
the web app puts them on it.
- Student experience: the student practises in the app, opens "Ranks", and finds strangers or "No results yet".
- Change, option A (preferred): replace the tab with "Progress" (which today is reachable only from Home and
  Profile) and move the leaderboard to a card on Progress. Option B: keep the tab, and add the explanation and
  "Join the Telegram group" button described in section 12.

### 1.5 Page titles and names differ for the same place: Medium
- Home is called "Home" (tab), "Ethiopian Student Helper" (header, `AppShell.tsx:41`), "Dashboard"
  (`OnboardingPage.tsx:403` "Go to Dashboard", `StudyPlanPage.tsx:55`).
- "Mistake Review" / "Study Notes" (title case, `AppShell.tsx:35-36,50`) next to "Study plan" / "Ask a question"
  (sentence case).
- "Subscription" (`AppShell.tsx:37,51-52`), "Free plan" (Profile), "Subscribe for N ETB/year" (button); the
  product owner calls it "Premium".
- Change: one name per place, sentence case: "Home", "Practice", "Exams", "Progress", "Profile", "Ask a
  question", "Study notes", "Study plan", "My mistakes", "Premium". Header on `/` reads "Home".

### 1.6 Offline banner text is 12px: Low
`AppShell.tsx:129-131`: `text-xs`. Change to `text-sm`, and shorter wording: "No internet. You can still read
notes and plans you opened before. Practice needs internet."

### 1.7 Error messages can be empty or vague: High
`lib/api.ts:35-42` uses `res.statusText` when the body is not JSON. Over HTTP/2, `statusText` is always an empty
string, so a 502/504 from the proxy shows an **empty red box**. slowapi's 429 body is `{"error": ...}` with no
`detail`, so it also falls back to an empty `statusText`. `lib/apiAuth.ts:20-26` turns every FastAPI 422 (where
`detail` is an array) into "Something went wrong. Please try again."
- Change in `friendlyDetail` / `request`: map by status when there is no usable message:
  - 429 → "Too many tries. Please wait one minute and try again."
  - 500-504 → "Our server is having a problem. Please try again in a few minutes."
  - 422 → take `detail[0].msg` and the field name: for example "Email: please enter a valid email address."
  - empty string → "Something went wrong. Please try again."

### 1.8 Error banners appear at the top of long pages: Medium
In practice and exam sessions, `setError` puts the banner above the question (`PracticeSession.tsx:88`,
`EsslceSession.tsx:169`). On a phone the student is scrolled down at the options, so they never see it; the
option just stays selected and nothing happens.
- Change: show answer-submission errors directly under the options, with a "Try again" button that resends the
  same answer.

### 1.9 Small grey hint text everywhere: Medium
`text-xs text-zinc-500` / `text-zinc-400` is used for meaningful information: Home tile hints (`Dashboard.tsx:179`),
study-plan minutes (`StudyPlanTaskRow.tsx:34`), readiness explanation (`ReadinessCard.tsx:36,44`), paper title in
questions (`EsslceSession.tsx:205`), citations, leaderboard secondary lines, Profile hints.
- Change: body text minimum `text-[15px]`, secondary text minimum `text-sm` (14px) in `text-zinc-600`. Keep
  `text-xs` only for decorative labels.

---

## 2. Signup, login, forgot password

### 2.1 Login field says "Email" but phone numbers also work: Low
`Login.tsx:60`. Older accounts log in with a phone number.
- Change label to "Email or phone number" and add `inputMode="email"` with `autoCapitalize="none"` so the phone
  keyboard does not capitalise the first letter of an email (a common cause of "wrong password" for new users).
  Same in `ForgotPassword.tsx:82`.

### 2.2 Referral code field adds a step for everyone: Low
`Signup.tsx:108-115`. Most students have no code; an empty "Referral code (optional)" box makes them wonder if
they need one.
- Change: when no code came from the link, hide it behind a text button "I have an invite code". When a code
  came from `?ref=`, show it filled in with the line "Invited by a friend: code 7K3PQRXM".

### 2.3 Signup hint is 12px: Low
`Signup.tsx:75-77`: `text-xs`. Change to `text-sm` and shorten: "Use an email you can open. If you forget your
password, we send a code there."

### 2.4 "No reset channel" instructions ask the student to type a bot command: Medium
`ForgotPassword.tsx:110-140`. The student must open Telegram and type `/login email password`.
- Change: lead with the contact: "We can't reset this account automatically. Message us on Telegram and we will
  help you." with a full-width button "Message us on Telegram" (channel or support URL). Keep the bot command
  text as a smaller second option.

### 2.5 Email-only signup gives no help when email is wrong: Low
422 from the server turns into "Something went wrong" (see 1.7). Fixed by 1.7.

---

## 3. Onboarding (`pages/onboarding/OnboardingPage.tsx`)

### 3.1 "Skip for now" skips every remaining step, including the stream: High
`OnboardingPage.tsx:242,274,313,344` all pass `onSkip={finish}`, which ends onboarding. On the stream step this
leaves `stream` empty, so the student then sees subjects of both streams everywhere (the server filters by stream
in `config/constants.py subject_visible`).
- Student experience: a low-tech student taps the faint "Skip" thinking it skips one question; they land on Home
  with a wrong subject list.
- Change: remove "Skip" from the stream step (it is one tap and required for correct content). On other steps
  make "Skip" go to the next step (`goNext`), and label it "Skip this question".
  Raise its contrast: `text-white/45` → `text-white/80`, and make it a 44px-tall button.

### 3.2 Subjects step starts with nothing selected: Medium
`OnboardingPage.tsx:270-306`. The student must tap each subject; tapping "Continue" with none selected is allowed.
- Change: pre-select all subjects of the chosen stream and change the title to "These are your subjects. Tap one
  to remove it." Most students study all of them.

### 3.3 Heavy animation on cheap phones: Medium
`Background()` (`:414-429`) runs three 300-380px blobs with `filter: blur(60px)` (`onboarding.css:14`), eight
floating icons, `backdrop-filter: blur(14px)` on every card (`onboarding.css:96`), blur in every step transition
(`onboarding.css:42-47`) and 36 confetti pieces. Only `prefers-reduced-motion` turns it off, which cheap phones
almost never set.
- Student experience: the first screen after signup stutters or freezes on a low-end Android phone; taps lag.
- Change: drop the blur filters (use a plain semi-transparent background on `.ob-glass`), keep at most the
  gradient and one gentle animation. Also turn the animations off when `navigator.hardwareConcurrency <= 4` or
  `navigator.deviceMemory <= 2`.

### 3.4 Small back button and jargon: Low
- Back button is `size-9` (36px), `:172-178`. Change to `size-11`.
- `:212` "Everything you need to pass the ESSLCE" → "Everything you need to pass the Grade 12 national exam."
- `:32` "ESSLCE exam bank" → "Past national exams". `:311` "When is your ESSLCE?" → "When is your national
  exam?"
- `:403` "Go to Dashboard" → "Start studying".
- `:383` "Your study plan is ready." is shown even when the student skipped everything. Show it only when a plan
  exists; otherwise "You can set up your study plan later from Profile."

---

## 4. Home (`pages/Dashboard.tsx`)

### 4.1 No main action: High
The page is a stack of cards (install, countdown, readiness, review, plan, four tiles). None says "start here".
For a new student with no plan, nothing on Home leads to a question.
- Change: add one large primary button at the top, under the countdown: **"Practise now"**, `Button size="lg"
  fullWidth`. It opens the next task of today's plan if one exists, otherwise a 10-question past-exam practice
  set in the student's first selected subject (`/exams/national/<subject>/session?mode=practice`). Under it, one
  line: "10 questions from past national exams in <Subject>."

### 4.2 "Set up your profile" has no button: High
`Dashboard.tsx:150-151`: "Set up your profile to get a personalized plan here."
- Change: "You don't have a study plan yet." plus a button "Make my study plan" → `/onboarding?edit=1`.

### 4.3 Study-plan tick circle is 24px; "View full week" is 12px: High
`StudyPlanTaskRow.tsx:20-29`: `size-6`. `Dashboard.tsx:144`: `text-xs`.
- Change: make the tick button 44×44 (keep the visible circle at 28px inside a 44px tap area). "View full week" →
  `text-sm`, padded to 44px tall, wording "See the whole week".
- Also: tapping the task text opens the task, tapping the circle marks it done. Students will not know the
  difference. Add a visible "Start" chevron on the right and change the circle's `aria-label` to "I did this".

### 4.4 Review chips use an unexplained number: Medium
`Dashboard.tsx:116-137`: chips read "Biology · 4".
- Change chip text to "Biology: 4 questions", the card title to "Practise your old mistakes", and the
  explanation to "Questions you got wrong come back after 1, 3 and 7 days until you get them right." (keep).
  Chips are `py-1.5` (about 32px); make them `py-2.5`.

### 4.5 Exam date shown as raw ISO text: Low
`Dashboard.tsx:109`: "2027-06-15". Format with `toLocaleDateString("en-GB", { day: "numeric", month: "long",
year: "numeric" })` → "15 June 2027". "days to your ESSLCE" → "days to your national exam". Same in
`StudyPlanPage.tsx:73`.

### 4.6 Readiness card wording: Medium
`ReadinessCard.tsx:27,37,45`.
- "Exam readiness" → "Your expected exam score".
- "Answer 7 more to see a projection" → "Answer 7 more questions to see your expected score".
- "Based on 30% of the exam - practise more units to firm it up" → "We have only seen you answer topics worth
  30% of the exam. Practise more topics to make this number more accurate."

### 4.7 Install banner close button is tiny: Low
`InstallAppCard.tsx:37-41`: 16px icon, no padding. Make it a 44×44 button. Its "Install" button is `size="sm"`
(fixed by 1.1).

---

## 5. Practice (textbook questions): `pages/practice/*`

### 5.1 Two "Practice" features with the same name: High
Bottom tab "Practice" = textbook quiz questions (`QuizQuestion`); Exams → subject → "Practice" = past national
exam questions. Mistakes and Progress then need a 4-way switch "Practice / ESSLCE / Model / Pilot" to separate
them.
- Change (wording only; the systems stay separate): rename the tab and page to **"Textbook questions"** (tab
  label "Textbook"), and the exam mode to "Practise past exam questions". In Mistakes and Progress label the
  switch "Textbook / National / Model / Pilot".

### 5.2 Grade switch with bare numbers that silently changes the grade on every page: Medium
`PracticeSubjects.tsx:28-46` (same in `NotesSubjects.tsx:28-46`, `ExplainPage.tsx:56-74`). Buttons read "9",
"10", "11", "12" under the label "Grade", 40px tall. `setGradeLevel` (`lib/auth.tsx:83-86`) changes the grade in
local storage for the whole app but not on the server, so Home, Notes and Ask now show a different grade than the
profile.
- Change: label each button "Grade 9"... (as on Signup), `h-11`. Show the switch collapsed by default: "Showing
  Grade 12 · Change". Keep the override page-local (component state) instead of writing the global grade; the
  student's real grade changes only from Profile.

### 5.3 Main action "Start" is a small button inside a card: Medium
`PracticeUnits.tsx:42-50`: "Mixed practice" card with a 32px "Start" button; the unit cards below are fully
tappable. Inconsistent and small.
- Change: make the whole "Mixed practice" card a `CardButton`, brand-coloured, title "Practise all topics", hint
  "We mix questions from every topic and repeat the ones you miss."
- "Focus on weak units" / "3 unit(s) need more work" → "Practise your weak topics" / "3 topics need more work".
- Badge "Not enough data" (`lib/levels.ts:15`) → "Not started".
- "62% accuracy" → "62% correct".

### 5.4 Practice session details: Medium
`PracticeSession.tsx`
- `:105`: the question is plain text, while explanation and options go through `MathText`. Formulas in questions
  show as raw LaTeX. Wrap in `<MathText>`, as in `EsslceSession.tsx:211`.
- `:152-155`: "Next question" shows a "redo" arrow icon (`RotateCcw`); "New set" is unclear. Use an arrow-right
  icon; label the last one "Next 5 questions".
- `:143-145`: the supporting quote is italic grey 14px with quote marks and no label. Add a label "From your
  textbook:" and use normal (not italic) `text-[15px] text-zinc-700`.
- `:129`: "Not quite" → "Wrong". Plain and unambiguous for second-language readers.
- No way to stop and see a score. Add a secondary "Finish" button next to "Next question" that shows "You got 7
  of 10 correct" with "Practise again" and "Back to topics".

### 5.5 Empty state has no action: Low
`PracticeSession.tsx:91-97`. Add a button "Choose another topic" → `/practice/<subject>`.

---

## 6. Exams: sections, subject, mode picker, papers, cover, units (`pages/esslce/*`)

### 6.1 Too many steps and choices before the first question: High
Path: Exams tab → pick a section (3 cards) → pick a subject → mode picker with up to 5 cards plus a "By unit" and
a "By skill" list (`EsslceModePicker.tsx:53-157`) → session.
- Change:
  1. On the Exams tab, show the student's subjects for national exams directly, with "Model exams" and "Pilot
     exams" as two smaller cards at the bottom. National exams are what most students want.
  2. Mode picker: one large primary card "Practise questions" (one at a time, answer shown right away). Below it,
     two secondary cards: "Take a full past exam" and "Practise one topic". Remove "Diagnostic test" from this
     list (offer it once, as a suggestion on the subject page for a student with 0 answers: "New here? Take a
     15-question test to see where you stand.").
  3. Remove the "By unit" / "By skill" lists at the bottom (`:116-157`). They repeat "Practice by topic", their
     rows are about 28px tall (`py-1`), and the label "skill" is unexplained.

### 6.2 Exam section names and descriptions are jargon: High
`lib/examSections.ts:8-21`, `AppShell.tsx:23-25,44-46`.
- "ESSLCE exams" / "Past Grade 12 national exams (ESSLCE) set by EAES." → **"National exams"** / "Real Grade 12
  national exams from past years."
- "Model exams" / "Mock exams prepared by education bureaus and schools in the national exam format." → "Model
  exams" / "Practice exams made by schools and education offices, in the same style as the national exam."
- "Pilot exams" / "EAES trial exams given before the national exam." → "Trial exams" / "Practice exams the exam
  agency gave before the real national exam."

### 6.3 Mode picker wording: Medium
`EsslceModePicker.tsx`
- `:43-49`: "12/30 correct so far - weakest area: Unit 3" → "You got 12 of 30 right. Your weakest topic: Unit 3."
- `:76`: "Questions your last attempt missed." → "Only the questions you got wrong before."
- `:88-90`: "Pick a unit, then practice questions on it pooled across every past paper." → "Choose a topic. You
  get questions on it from all past exams."
- `:101`: "A full past paper, timed, results at the end." The session shows no timer (`EsslceSession.tsx` never
  reads `duration_minutes`). Either add the timer (exam-layout work) or change to "A full past exam. You see your
  score at the end."
- `:64`: "Review what you got wrong" is shown only when a "recommendation" exists. Show it whenever
  `progress.attempted - progress.correct > 0`.

### 6.4 Papers and cover page: Medium
- `EsslcePapers.tsx:59`: the "Start" badge looks like a button but is 20px tall; the whole card is the button. Fine
  to keep, but make the badge text "Start exam" and the paper title the main line ("2015 E.C. national exam").
- `EsslceCover.tsx:52-66`: the cover repeats the agency's full English name in 12px uppercase. Replace with
  plain facts the student needs before starting:
  "60 questions · about 2 hours. You can go back and change answers. Your score shows when you press Submit.
  If you leave this page, your answers are lost." (Last sentence until 7.1 is fixed.)
- `EsslceCover.tsx:71-73`: "General directions" → "Instructions from the exam paper".

### 6.5 Units page: Medium
`EsslceUnits.tsx`
- `:48-50`: "questions are pooled across every past paper that covers it" → "You get questions on this topic from
  all past exams."
- `:76` / `UnitInsightPanel.tsx:26-32`: "How it's tested" is a 12px link under each card (about 18px tall).
  Make it a 44px row "How this topic comes in the exam ▾". Its loading text "Reading past exams..." can take
  several seconds; add "This can take up to 20 seconds the first time."
- `:82-104`: skill cards appear below unit cards with no heading. Add a heading "Question types" with one line
  "For example: reading, grammar, vocabulary".

### 6.6 Empty states without action: Low
`EsslceSubjects.tsx:24-26`, `EsslcePapers.tsx:34-36`, `EsslceUnits.tsx:54`, session `EsslceSession.tsx:171-173`.
Add a description and a button: for example "No questions for this choice yet." + "Practise all questions in
<Subject>".

---

## 7. Exam session and results (behaviour only; layout is being redone)

### 7.1 Leaving the exam loses all answers with no warning: High
`EsslceSession.tsx:150-155` back link, the tab bar, and the phone back button all leave immediately. Answers live
only in component state (`answers`, `results`).
- Change: in `mode=exam` and `mode=diagnostic`, block navigation with React Router's `useBlocker` and a
  `beforeunload` handler; show a dialog "Leave the exam? Your answers will be lost." with buttons "Stay" (primary)
  and "Leave". Better: save `answers` to `sessionStorage` keyed by paper id and offer "Continue your exam" on
  return.

### 7.2 Results page is a dead end: High
`EsslceSummary.tsx:69-87`: a list of "Item 12 ✓/✗" with a unit name in 12px grey. The student cannot see the
question, their answer, the correct answer or an explanation. The only button is "Done".
- Change: make each row tappable to open that question in review mode (stem, options with their choice and the
  correct one marked, explanation, "Explain more"). Add two buttons above the list: "Practise the ones I got
  wrong" (primary, `mode=practice&incorrectOnly=1`) and "Back to <Subject>". Rename "Item 12" → "Question 12".

### 7.3 A 10-question practice set ends with "Mock exam complete": Medium
`EsslceSummary.tsx:57`: any mode other than `diagnostic` shows "Mock exam complete", including `mode=practice`
(practice sets also end on this page through `advance()` → `finish()`, `EsslceSession.tsx:114-123`).
- Change: `practice` → "Practice set finished", `exam` → "Exam finished", `diagnostic` → "Test finished".
  Add one sentence of meaning: "You got 7 of 10 right (70%)."

### 7.4 Auto-advance in exam mode hides the chosen answer: Medium
`EsslceSession.tsx:104-106`: in exam mode, picking an option jumps to the next question at once.
- Student experience: they tap, the screen changes, and they are not sure their answer counted; a mis-tap goes
  unnoticed. Real paper exams do not move on by themselves.
- Change: stay on the question, show the choice selected, and let "Next" move on. (Coordinate with the exam
  layout work.)

### 7.5 Submit confirmation uses the browser dialog and "question(s)": Low
`EsslceSession.tsx:138`: `window.confirm("3 question(s) are still unanswered. Submit anyway?")`.
- Change to an in-app dialog: "You have not answered 3 questions. Submit now?" Buttons "Go back" and "Submit".
  Correct plural: "1 question" / "3 questions".

### 7.6 Feedback wording: Low
`:238` "Not quite" → "Wrong". `ElaboratePanel.tsx:37` "Explain more" is good; its card title "Deeper
explanation" (`:45`) → "More explanation". `AskChatPanel.tsx:49` "Ask about this" → "Ask a question about this".

### 7.7 Diagram images sent as base64 inside the question JSON: Low (data use)
`EsslceSession.tsx:198-203`: `diagram_image_base64` arrives inside each `next` response. Base64 is a third larger
than the image and cannot be cached by the browser, so a student who retries the same set downloads the photos
again.
- Change (backend + frontend): serve diagrams from an image URL with long cache headers and `loading="lazy"`; keep
  them as compressed JPEG/WebP at most 1000px wide.

---

## 8. My mistakes (`pages/mistakes/MistakesPage.tsx`)

### 8.1 Empty state says "everything is correct" to a student who has answered nothing: High
`:41-54` fills the subject list from the **catalog** (`practice.subjects` / `esslce.subjects`), not from subjects
with mistakes, and auto-selects the first. `:126-131` then shows "No mistakes to review. Everything you've
answered recently in this subject is correct. Nice work."
- Change: list only subjects with at least one mistake (needs a small backend endpoint or a count per subject). If
  none: "No mistakes yet. When you get a question wrong, it comes here so you can practise it again." + button
  "Start practising".

### 8.2 Default tab is "Practice" even when the student only did exams: Medium
`:32`. Default to the source the student used most recently (or the first with mistakes). Tab labels: see 5.1.

### 8.3 Each mistake card is long: Low
Every card shows the full question, four options, explanation and a "Why did B look right?" button. On a 360px
phone one card fills more than a screen.
- Change: collapse cards to the question's first line plus "Your answer: B · Right answer: C"; tap to expand.

---

## 9. Study notes (`pages/notes/*`)

### 9.1 Grade switch: see 5.2. Medium

### 9.2 Empty state uses developer words: Medium
`NotesSubjects.tsx:55`: "There isn't any indexed textbook content for Grade 12 yet." → "Notes for Grade 12 are not
ready yet. Try another grade or check again soon."

### 9.3 Notes cost a free AI use and the student is not told: Medium
`NotesDetail.tsx:81-93` starts generating as soon as the page opens; for a free user this may use one of the free
AI uses (paywall 402 path at `:90`).
- Change: if the student is on the free plan, show before loading: "Making notes uses 1 of your 8 free AI uses
  (3 left)." with "Make notes" / "Back". Or make notes free once cached, if the backend allows it.

### 9.4 Small citation text and button pair: Low
- `NotesDetail.tsx:42-46`: 12px grey source line. Change to `text-sm text-zinc-600`, prefix "From your textbook:".
- `:135-145`: "Practice this unit" + "PDF". "PDF" is not plain English for everyone → "Save as PDF". PDF download
  pulls jsPDF + html2canvas (about 175KB compressed); add "(uses about 200 KB of data)" under the button.

---

## 10. Ask a question (`pages/explain/ExplainPage.tsx`)

### 10.1 Subject is a free-text box: High
`:76-90`: `TextInput` with a `<datalist>`. On many Android browsers the suggestion list is hidden or hard to tap;
students type "bio" or "Biology " and the request fails or searches the wrong book.
- Change: replace with tappable chips of the student's subjects (from `practice.subjects`), one pre-selected (the
  first in `subjects_selected`). Label "Which subject?".

### 10.2 The answer does not render formulas: Medium
`:118`: `result.answer` is plain text with `whitespace-pre-wrap`; every other AI answer uses `MathText`. Physics or
maths answers show raw `\frac{}{}`. Wrap in `<MathText>`.

### 10.3 Free-use limit is a surprise: Medium
The student learns about the limit only when the 402 arrives (`:41`).
- Change: under the Ask button, for free users: "Free: 3 of 8 AI answers left. Get Premium for unlimited." with a
  link to `/subscribe`.

### 10.4 Grade switch at the top pushes the question box down: Low
See 5.2. Put the question box first, the subject chips second, and the grade as "Grade 12 · Change".

### 10.5 "Sources" heading in 12px uppercase: Low
`:121-123` → "From your textbook" in `text-sm`.

---

## 11. Study plan (`pages/studyplan/StudyPlanPage.tsx`)

### 11.1 Jargon and long warnings: Medium
- `:79-83`: "There isn't quite enough time at your current daily pace to cover everything at least once before the
  exam (about 45 extra minutes would be needed). This plan prioritizes the units that are tested most on real
  ESSLCE papers." → "You don't have enough time to study everything before the exam. Study 45 more minutes a day,
  or follow this plan: it puts the most-tested topics first." Add a button "Change my daily time" →
  `/onboarding?edit=1`.
- `:106`: "Curriculum coverage" → "How much of each subject you have studied".
- `:123` and `Dashboard.tsx:154`: `rationale` text in 12px; make it `text-sm`.
- `:89-93`: "Your stream usually also includes: ... Add them from your profile" → add a button "Add these
  subjects".

### 11.2 "Today" can be yesterday's plan after midnight: Low
`lib/studyPlanTasks.ts:23-25`: `todayIso()` uses `toISOString()` (UTC). Ethiopia is UTC+3, so from 00:00 to 03:00
local time "Today" points at the previous day and Home shows no plan. Build the date from local `getFullYear()`,
`getMonth()`, `getDate()`.

---

## 12. Progress (`pages/progress/ProgressPage.tsx`)

### 12.1 Same catalog-subject problem as Mistakes: Medium
`:62-75`: first catalog subject is auto-selected; a student who practised only Chemistry sees Biology with zeros.
Default to the subject with the most recent answers.

### 12.2 Wording: Medium
- `:242` "Topic mastery" → "Your topics".
- `:214` "Questions attempted" → "Questions answered".
- `:275` "48% accuracy so far" → "48% correct so far".
- `:200` "3-day study streak" → "You studied 3 days in a row".
- Source switch labels: see 5.1.

### 12.3 Main action is a small button at the bottom: Low
`:267-281`: the "Focus on <weak topic>" card with a 32px "Practice" button sits last. Move it to the top, make the
whole card the button: "Practise your weakest topic: <name>".

---

## 13. Ranks / leaderboard (`pages/leaderboard/LeaderboardPage.tsx`)

### 13.1 No explanation of where ranks come from, and no way to join: High
`:86-92`: "Latest mass practice" / "Join tonight's practice in the Telegram group to show up here." No link.
- Change: at the top of the page, a card: "Every evening at <time>, students answer the same questions together in
  our Telegram group. The best scores show here." with a full-width button **"Join the Telegram group"** (see
  section 16). "Latest mass practice" → "Last night's group practice". "Most consistent" → "Most days taking
  part".

### 13.2 One failed request hides the whole page: Medium
`:65,70,74,78`: any of three requests failing replaces everything with an error. Load the sections independently
and show a per-section "Couldn't load. Try again" button.

### 13.3 Long names break the row; own row not marked: Low
`RankRow` `:36`: name has no `truncate`/`min-w-0`; long full names push the score off a 360px screen. Add
`min-w-0 truncate`. Highlight the student's own row (`entry.user_id === profile.userId`) with `bg-brand-50` and
"(you)".

---

## 14. Premium / subscription (`pages/payments/CreditsPage.tsx`, `BuyPage.tsx`, `components/payments/SubscribeCta.tsx`)

### 14.1 The plan page does not say what Premium gives, in plain words: High
`CreditsPage.tsx:49-52,67-71`: "3 / 8 free previews used" and a 12px grey footer: "...across notes, explain,
elaborations, and ask-about-question..."
- Change: title "Premium", then a short list with ticks:
  - "Unlimited answers from your textbooks"
  - "Unlimited study notes for every topic"
  - "Unlimited 'Explain more' and questions about any exam question"
  - "Join the daily practice group on Telegram"
  Then "Free plan: you have used 3 of 8 free AI uses." Then the button "Get Premium: <price> Birr for one year".
  Use "Birr" in visible text (students say Birr; ETB is the bank code).
- Show the free trial if not used: "Or try Premium free for 7 days: connect our Telegram bot." with the "Connect
  Telegram bot" button (section 16).

### 14.2 Payment page has no steps, no copy buttons, no account name, no logos: High
`BuyPage.tsx:85-98`: one sentence, then "Telebirr: 09..." and "CBE: 1000..." in grey 14px.
- Change to numbered steps, each in its own card:
  1. **"Send <price> Birr"**: two large cards side by side or stacked, each with the bank logo (Telebirr, CBE;
     the owner is adding the image files), the number in large text (`text-xl font-semibold tabular-nums`), a
     **"Copy number"** button (44px), and the line **"Account name: Dawit Mekonnen Kassa"**, so the student can
     check the name the app shows before they confirm the transfer.
  2. **"Find the transaction ID"**: "After paying, Telebirr sends you an SMS. The transaction ID is the code
     like 'CK12AB34CD'." (Add a small example image of where it appears, compressed to under 30KB.)
  3. **"Send us your receipt"**: the existing ID field and photo buttons.
- Label "Transaction ID from your receipt" → "Transaction ID (from the SMS or receipt)".
- Submit button "Submit" → "Send receipt".
- Add a help line at the bottom: "Problem paying? Message us on Telegram." with a link.
- Logo files: export at 2× display size (for example 96×96px), compress (PNG with a palette or WebP, under 10KB
  each). `frontend/images/telebirr-logo-495.png` is 495px; do not ship it at that size.

### 14.3 After submitting, the next step is unclear: Medium
`BuyPage.tsx:55-74`: shows the server's message and "Done".
- Change for `pending`: "We got your receipt. We usually check it within a few hours. We will send you a message on
  Telegram when Premium is on." If Telegram is not linked, add the "Connect Telegram bot" button here, because
  that is how the approval message arrives. Button "Done" → "Back to studying" → `/`.

### 14.4 Paywall card is shown in place but gives no reason to trust: Low
`SubscribeCta.tsx:18-21`: message + "Subscribe for N ETB/year". Add one line under the button: "Pay once with
Telebirr or CBE. No automatic charges." Button text: "Get Premium: <price> Birr / year".

---

## 15. Profile and delete account

### 15.1 Connecting the Telegram bot requires typing a command with the password: High
`Profile.tsx:103-124`: the student taps "Connect", reads "Open the bot and send: `/login your@email.com <your
password>`", must switch apps, type the command exactly, including the password, into a chat.
- Student experience: most low-tech students will not finish this; those who do have typed their password into a
  chat history.
- Change (needs backend and bot work, so it is a scope change): issue a one-time link token from the API
  (`POST /v1/auth/telegram-link-token` → short random token, valid 10 minutes), open
  `https://t.me/<bot>?start=<token>`, and have the bot's `/start <token>` handler link the account. The web
  button then is one tap: "Connect Telegram bot". Until that exists, keep the command but add a "Copy command"
  button and pre-fill everything except the password.
- Tell the student why: "Connect the bot to get 7 days of Premium free, practice reminders, and password reset by
  Telegram."

### 15.2 Small Edit button and no visible help: Medium
- `Profile.tsx:76-81`: "Edit" is `text-xs`, about 28px tall. Make it `h-11`, label "Edit my details".
- No "Help" or "Contact us" anywhere in the app. Add a row in "Your account": "Get help" → Telegram channel or a
  support chat.

### 15.3 Group row for subscribers only, shown to everyone: Medium
`Profile.tsx:139-145`: "Daily mass practice group" / "Subscribers only. Link the bot first so your join request is
approved." A free student taps, asks to join, and is silently not approved.
- Change: for free users, show the row as "Daily practice group (Premium)" and send them to `/subscription`; for
  Premium users without the bot linked, send them to the bot connect step first.

### 15.4 Section headings and hints are 12px: Low
`Profile.tsx:176,210`. Use `text-sm`.

### 15.5 Delete account page: Low
`DeleteAccountPage.tsx` is clear. Two small points: "Cancel" (`:72-74`) is a 20px text link; make it a secondary
`Button` so it is as easy to hit as "Delete my account". Point 5 of the list ("If you have referral earnings,
withdraw them first; deleting is blocked until they're paid") → "If you have referral money waiting, withdraw it
first. You can't delete the account until it is paid."

### 15.6 Referral card wording: Low
`ReferralCard.tsx:79,84-86,205`: "Refer & earn" → "Invite friends, earn money". Stat labels are 11px
(`text-[11px]`); make them `text-xs`.

---

## 16. Where to add Premium, Telegram group and Telegram bot buttons

`PublicConfig` already carries `telegram_channel_url` and `telegram_bot_url` (`lib/api.ts:104-112`); the profile has
`private_group_url` and `telegram_linked`. Build three shared components so wording and look stay the same
everywhere: `<GetPremiumButton>`, `<JoinTelegramGroupButton>`, `<ConnectTelegramBotButton>`. Each hides itself
when it does not apply (already Premium; bot already linked; URL not configured).

| # | Page / file | Where exactly | Button | Text |
|---|---|---|---|---|
| 1 | Home, `Dashboard.tsx` | A card under the "Practise now" button (4.1), only for free users who have not used the trial and have no bot linked | Connect bot | "Get 7 days of Premium free" / "Connect our Telegram bot" |
| 2 | Home, `Dashboard.tsx` | Same slot, for free users after the trial or once the bot is linked | Premium | "Unlimited answers and notes for <price> Birr a year" / "Get Premium" |
| 3 | Home, `Dashboard.tsx` | Small card at the bottom, under the four tiles | Join group | "Practise with other students every evening" / "Join the Telegram group" |
| 4 | Ranks, `LeaderboardPage.tsx` | Top of page, the explanation card (13.1); also inside each empty state | Join group | "Join the Telegram group" |
| 5 | Profile, `Profile.tsx:103-124` | Replace the "Telegram bot · Connect" row's hidden help with a direct button | Connect bot | "Connect Telegram bot (7 days Premium free)" |
| 6 | Profile, `Profile.tsx:94-101` | Under the "Subscription" row for free users | Premium | "Get Premium" |
| 7 | Premium page, `CreditsPage.tsx` | Under the "Get Premium" button | Connect bot | "Or try Premium free for 7 days: connect our Telegram bot" |
| 8 | Payment result, `BuyPage.tsx:55-74` | Under the pending message, if bot not linked | Connect bot | "Connect Telegram to get a message when Premium is on" |
| 9 | Payment page, `BuyPage.tsx` | Bottom help line | Join group / channel | "Problem paying? Message us on Telegram" |
| 10 | Paywall card, `SubscribeCta.tsx` | Under "Get Premium", if trial unused | Connect bot | "Or try free for 7 days with our Telegram bot" |
| 11 | Ask a question, `ExplainPage.tsx` | Under the Ask button, free users only (10.3) | Premium | "3 of 8 free answers left · Get Premium" |
| 12 | Exam results, `EsslceSummary.tsx` | After the score card, below "Practise the ones I got wrong" | Join group | "Compete with other students tonight · Join the Telegram group" |
| 13 | Exam session feedback, `EsslceSession.tsx:255-258` | No new button; the existing "Explain more"/"Ask" already show the paywall card | none | Do not add more buttons inside the question area |
| 14 | Onboarding done step, `OnboardingPage.tsx:372-406` | Above "Start studying", secondary style | Connect bot | "Connect Telegram for reminders and 7 free Premium days" |
| 15 | Forgot password, `ForgotPassword.tsx:97-140` | `email_busy` and `no_channel` states | Contact on Telegram | "Message us on Telegram" |

Rules for these buttons: never more than one Premium prompt on a screen; never inside an active exam; Telegram
buttons open with `target="_blank"` and the Telegram icon (`components/ui/icons/TelegramIcon.tsx`) so students
recognise them.

---

## 17. Data use

### 17.1 The service worker downloads about 1.7 MB on the first visit: Medium
`vite.config.ts:41`: `globPatterns: ['**/*.{js,css,html,svg,png,ico}']` precaches every JS chunk. A build shows
"precache 69 entries (1714 KiB)", including `jspdf` (391KB), `html2canvas` (202KB), `index.es` (160KB, a jsPDF
dependency) and `purify` (30KB), used only by the "PDF" button in notes; and `icon-512.png` (104KB).
- Student experience: the first visit downloads all of it in the background on mobile data, even if they never
  save a PDF.
- Change: add `globIgnores: ['**/jspdf*', '**/html2canvas*', '**/index.es-*', '**/purify*', 'icon-512.png']` and
  let those load on demand. Rename-proof alternative: give the PDF chunks a `manualChunks` name like `pdf-*` and
  ignore `**/pdf-*`.

### 17.2 KaTeX in the shared chunk: Low
`MathText` chunk is 265KB (79KB compressed) and loads on the first page with any question. Acceptable, since nearly
every study page needs it; leave it unless the Home page starts to load it (it does not today).

### 17.3 New logo images: Low
See 14.2: ship logos under 10KB each.

---

## 18. Wording table (replace everywhere)

| Now | Replace with | Where (main places) |
|---|---|---|
| ESSLCE / ESSLCE exams | National exam / National exams | `examSections.ts`, `AppShell.tsx`, `Dashboard.tsx`, `OnboardingPage.tsx`, `StudyPlanPage.tsx`, Mistakes/Progress tabs |
| EAES, NEAEA, EUEE | the exam agency (or remove) | `examSections.ts`, `EsslceCover.tsx` |
| Pilot exams | Trial exams | `examSections.ts`, `AppShell.tsx` |
| Diagnostic test | Quick level test | `EsslceModePicker.tsx`, `EsslceSummary.tsx`, session submit button |
| Mock exam | Full past exam | `EsslceModePicker.tsx`, `EsslceSummary.tsx` |
| unit / units | topic / topics | Practice, Exams, Progress, Study plan |
| skill | question type | Exams units page, Progress |
| pooled across every past paper | from all past exams | `EsslceModePicker.tsx`, `EsslceUnits.tsx` |
| Topic mastery | Your topics | `ProgressPage.tsx` |
| accuracy | correct | Practice units, Progress |
| Not enough data | Not started | `lib/levels.ts` |
| Not quite | Wrong | `PracticeSession.tsx`, `EsslceSession.tsx` |
| Item 12 | Question 12 | `EsslceSummary.tsx` |
| Mark for review / Marked | Come back later | session flag (coordinate with layout work) |
| mass practice | group practice | Leaderboard, Profile |
| free previews | free AI uses | `CreditsPage.tsx` |
| elaborations, ask-about-question, explain | "Explain more", questions about exam questions, textbook answers | `CreditsPage.tsx` |
| Subscription / Subscribe / Free plan | Premium / Get Premium / Free | `AppShell.tsx`, `CreditsPage.tsx`, `SubscribeCta.tsx`, `Profile.tsx` |
| ETB | Birr | all visible prices |
| Curriculum coverage | How much of each subject you have studied | `StudyPlanPage.tsx` |
| Dashboard | Home | `OnboardingPage.tsx`, `StudyPlanPage.tsx` |
| Refer & earn | Invite friends, earn money | `ReferralCard.tsx` |
| indexed textbook content | notes | `NotesSubjects.tsx` |
| Deeper explanation | More explanation | `ElaboratePanel.tsx` |
| PDF | Save as PDF | `NotesDetail.tsx` |

---

## 19. Implementation status (2026-12-22)

Done in `frontend/` unless listed below.

Shared pieces added or changed:
- `components/ui/Button.tsx`: sizes 44/48/56px (1.1). `components/ui/Card.tsx`: a `tone` prop replaces outside
  `bg-`/`border-` classes, which lost to the white default (the amber warning on the study plan showed white).
- `components/layout/AppShell.tsx`: one Back button in the header for every page below a tab (1.2); tabs Home,
  Textbook, Exams, Progress, Profile, with the ranks moved to a card on Progress (1.3, 1.4, option A); one name per
  place (1.5); offline banner (1.6).
- `lib/apiAuth.ts` `apiErrorFromResponse` / `friendlyDetail`: used by `lib/api.ts` and `lib/sse.ts`; never an empty
  banner, 429/5xx/422 mapped to plain sentences (1.7).
- `components/question/AnswerError.tsx`: a failed answer is shown under the options with "Try again" (1.8).
- `components/promo/PromoButtons.tsx`: `GetPremiumButton`, `JoinTelegramButton`, `ConnectTelegramBotButton` (section
  16). The bot button uses `POST /v1/auth/telegram-link-code` and opens the returned link.
- `lib/studyGrade.ts` + `components/ui/GradePicker.tsx`: the grade switch is page-local (`?grade=`), and the global
  `setGradeLevel` is removed (5.2).
- `components/ui/ConfirmDialog.tsx`: in-app Submit and Leave questions in the exam (7.5). The phone's Back button
  during an exam now asks too (7.1), through one extra history entry in `EsslceSession.tsx`.
- `vite.config.ts`: the PDF libraries and the 512px icon are no longer precached; the first visit precaches about
  880 KB instead of 1.7 MB (17.1).

Partly done or not done:
- 8.1 / 8.2 / 12.1: Mistakes and Progress still list every catalogue subject; the empty state is now correct and has
  a button, and the first subject shown is the student's own first subject (Mistakes starts at the section with
  questions due for review). Listing only subjects with mistakes needs a backend count per subject.
- 7.7: diagrams are still base64 inside the question JSON (backend change).
- 14.2: no example picture of where the transaction ID is; the step explains it in words.
- 15.1: "7 days free" is shown to every student without Premium as "New students get 7 days of Premium free", since
  the profile does not say whether this student can still get the trial.

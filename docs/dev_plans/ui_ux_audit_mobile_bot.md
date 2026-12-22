# UI/UX audit: Android app and Telegram bot (2026-12-22)

Who this is for: Ethiopian grade 9-12 students preparing for the ESSLCE (the Grade 12 national exam). Many have
little experience with apps, use cheap Android phones about 360dp wide, pay for mobile data, and read English as a
second language. Everything below was judged from the code (no device run). Line numbers are for the files as of
commit `aa4b717`.

Priority: **High** = a student loses work, gets stuck, or sees a wrong or broken message. **Medium** = a student
is likely to be confused or slowed down. **Low** = polish.

Scope note: the exam-session question/grid layout is being redesigned by another engineer. Findings about the exam
session here cover behaviour (back button, timer, auto-advance, data), not its layout.

---

## The five most important problems

1. **The Android back button silently throws away a mock exam (High).** No screen in the app uses `PopScope`
   (searched `lib/`: zero hits). In a timed mock exam (`esslce_screens.dart:309-582`) one press of Back, or a
   mistaken swipe, closes the session; every picked answer that has not been submitted and the timer are gone
   with no warning. The same Back press on any tab other than Home, or on onboarding step 2+, closes the whole
   app.
2. **The "free quota used up" message shows "Payment Required" instead of a real sentence (High).** The backend
   sends the 402 `detail` as an object (`backend/payments/entitlement.py:67-75`, `{"message": ..., "used",
   "quota"}`), but `detailText` in `mobile/lib/api/client.dart:34-40` only reads a string or a list. It falls
   back to the HTTP reason phrase, so every paywall (`PaywallNote`, Ask, Notes, Explain more, Ask about this
   question) shows the words "Payment Required". Login errors show "Invalid credentials" in the same raw way.
3. **Several screens hang forever on a spinner with no internet (High).** Onboarding's subjects step
   (`onboarding_screen.dart:46` and `:149`), My mistakes (`practice_screens.dart:263-271`) and My progress
   (`practice_screens.dart:380-388`) swallow or do not catch the error when the first request fails, so the
   student sees a spinner that never ends, no message and no Try again button. On onboarding this is a dead end
   before the student has seen any content.
4. **The bot gives a new student no way to sign up, and its main labels do not match what the buttons do
   (High).** The logged-out keyboard has only "🔐 Login" and "🆘 Help" (`telegram_bot/menu.py:64-67`); nothing
   says how to create an account, and the login prompt still mentions phone numbers, which signup no longer
   accepts. "🎓 ESSLCE past papers" also opens model and pilot exams; "❓ Ask the textbook" and "📷 Exam question"
   look like the same thing.
5. **Too many choices and too many steps before the first question, with no single obvious "start" action
   (Medium, affects everyone).** After signup the student does 3-4 onboarding steps, then lands on a Home screen
   with a plan card, six equal tiles, a readiness card and five bottom tabs, and no single big "Start practising"
   button. Reaching a mock exam takes 6 taps (Exams tab, section, subject, Mock exam, paper, Start). The bot
   asks for the grade again every time even though the account already has it.

---

## Android app

### Cross-cutting (every screen)

**A1. No back-button protection anywhere. High.**
- Where: whole app; `mobile/lib/router.dart:97-115` (`_Shell`), `esslce_screens.dart:450-480`
  (`EsslceSessionScreen.build`), `practice_screens.dart:137-204`, `onboarding_screen.dart:65-88`.
- What the student experiences: (1) in a mock exam, Back closes the exam and all unsaved picks and the timer are
  lost; (2) on the Practice, Exams, Ranks or Profile tab, Back exits the app instead of going to Home; (3) on
  onboarding step 2-4, Back exits the app instead of going to the previous step.
- Why it is hard: low-tech users press Back to "undo" or to close the keyboard; Android gesture navigation makes
  accidental Back swipes common on small phones.
- Change:
  - Exam session (`mode == 'exam'` and `mode == 'diagnostic'`, once at least one answer is picked): wrap the
    `Scaffold` in `PopScope(canPop: false, onPopInvokedWithResult: ...)` and show a dialog. Title: "Leave the
    exam?" Body: "Your answers will be lost and the timer stops. To keep your score, tap Submit instead."
    Buttons: "Stay" (default, filled) and "Leave exam".
  - Practice sessions (textbook and exam practice): no dialog needed (each answer is saved on the server), but
    show a snackbar on the screen they return to: "Your answers are saved."
  - `_Shell`: `PopScope(canPop: shell.currentIndex == 0, onPopInvokedWithResult: (didPop, _) { if (!didPop)
    shell.goBranch(0); })`. On Home, keep Android's default exit.
  - Onboarding: `PopScope(canPop: step == 0, onPopInvokedWithResult: ... step--)`.
  - Also, the exam timer and picks live only in widget state; if Android kills the app in the background (common
    on 2-3 GB phones when the student switches to the calculator or a message) the exam is lost. Save `picks`,
    `index` and the exam end time (not the remaining time) to local storage on every pick and offer "Continue
    your exam" on the cover screen. Medium.

**A2. Paywall and server messages are raw or broken. High.**
- Where: `mobile/lib/api/client.dart:31` (`errorMessage`), `:34-40` (`detailText`), `:114-121` (`_raise`);
  backend `routes_auth.py:114,142` ("Invalid credentials").
- What the student experiences: "Payment Required" above the Subscribe button; "Invalid credentials" on a wrong
  password; "Request failed (500)" on a server error; Pydantic validation text (for example "value is not a
  valid email address: An email address must have an @-sign.") for some form errors.
- Why it is hard: "credentials", "Request failed (500)" and "Payment Required" are technical words that do not
  say what to do next.
- Change:
  - `detailText`: when `detail is Map`, return `detail['message']` if present.
  - Map status codes to plain messages in `_raise` when the backend gives no usable string: 500-599 → "Our
    server has a problem right now. Please try again in a few minutes."; 429 → "Too many tries. Wait a minute,
    then try again."; 422 with a list → "Please check what you typed and try again."
  - Change the backend login 401 detail to "Wrong email or password. Check them and try again, or tap Forgot
    password." (fix at the source so the web app and the bot get it too).
  - Fix the shared code, not each screen: every screen goes through `errorMessage`.

**A3. Spinners that never end (no error, no retry). High.**
- Where: `onboarding_screen.dart:46` (`.catchError((_) => null)` leaves `streams == null`) and `:149` (spinner
  while `streams == null`); `practice_screens.dart:263-271` and `:380-388` (`_subjects()` has no try/catch; if
  it throws, `items`/`data` stays `null` and `FutureBuilder` with a null future shows the spinner forever).
- What the student experiences: a turning circle with nothing else; the Continue button stays grey.
- Change: on failure, set an error flag and show `ErrorState('No connection. Check your internet and try
  again.', onRetry: ...)`. On onboarding, also put the error under the list with a "Try again" button that
  re-calls `streams()`.

**A4. A signed-in student who opens the app offline gets a fake profile that never refreshes. Medium.**
- Where: `mobile/lib/state/session.dart:46-49`.
- What happens: offline at start, the profile becomes `{'user_id': '', 'onboarding_completed': true}`. Grade
  then defaults to 12 (`session.dart:35`), so a Grade 9 student sees "Hi, Student · Grade 12" and Grade 12
  textbook practice, notes and Ask defaults, even after the connection returns, until the app is restarted.
- Change: keep the last good profile in secure storage and use it offline; when any later request succeeds
  (or on app resume), call `refreshProfile()` if the stored profile is the offline copy. Show a thin banner on
  Home while offline: "You are offline. Some things will not load until you reconnect."

**A5. Small, grey text in many places. Medium.**
- Where: `ui/widgets.dart:123` (list subtitles 13sp grey), `:145-152` (section titles 13sp grey uppercase
  "STUDY SETTINGS", "UNITS", "BY TOPIC"), `home_screens.dart:172` (tile hint 12sp), `question_widgets.dart:216`,
  `practice_screens.dart:155` (12.5sp), `esslce_screens.dart:489`, citations at 12-12.5sp.
- Why it is hard: cheap phone screens are dim and often used outdoors; 12-13sp grey (`#71717A`) is hard to read.
- Change: minimum 14sp for any text a student must read; section titles in sentence case ("Study settings"),
  not uppercase with letter spacing. Test with Android font size set to "Large" (text scale 1.3): the Home tile
  grid (`childAspectRatio: 1.35`, `home_screens.dart:136`) and the 4-segment picker in Mistakes/Progress
  (`practice_screens.dart:220-229`) are the first places that will clip.

**A6. Images are decoded again on every rebuild; in a timed exam that is every second. Medium (data/battery).**
- Where: `ui/widgets.dart:141` (`Image.memory(base64Decode(base64))` inside `build`), used by the exam session
  (`esslce_screens.dart:494`), whose timer calls `setState` every second (`:343-350`).
- What happens: each second the whole question rebuilds, the base64 diagram is decoded again and, because a new
  byte list is a new `MemoryImage`, the picture is decoded again. On a low-end phone this drains battery and can
  make scrolling stutter.
- Change: decode once (convert `PageImage` to a `StatefulWidget` that keeps the `Uint8List`, or cache by
  question id) and move the clock into its own small widget with its own `Timer` so only the clock rebuilds.

**A7. No caching, so data is spent again on every visit. Medium (data).**
- Where: every `Loader` (`ui/widgets.dart:21-44`) refetches on each screen open; `ReadinessCard` loads on Home
  and again on Progress; subject, unit and paper lists never change during a day but are fetched every time.
- Change: an in-memory cache with a short lifetime (for example 10 minutes) in `EshApi` for subject lists, unit
  lists, papers, notes and readiness; keep generated notes on the phone once loaded. Show the cached copy first,
  then refresh in the background.

### Signup, login, forgot password (`screens/auth/auth_screens.dart`)

**B1. Referral code field confuses new students. Medium.** `:175`. A field labelled "Referral code (optional)"
on the first form makes students think they need a code. Change: hide it behind a text button "Have an invite
code?" that reveals the field; pre-fill it automatically when the app was opened from an invite link.

**B2. "Full name" is optional but not marked; the password rule is in the label. Low.** `:150`, `:163`. Change
labels to "Your name" with helper "So we can greet you. You can skip this." and "Password" with helper "At least
4 letters or numbers".

**B3. Signup subtitle uses jargon. Low.** `:148` "Practice past national, pilot and model exams." Change to
"Free to start. Practise real Grade 12 national exam questions."

**B4. Wrong password message. High** (see A2). Login shows "Invalid credentials". After the backend change, also
show the "Forgot password?" button directly under the error.

**B5. Forgot password dead end. Medium.** `:219-221`: "Contact support through our Telegram channel." has no
button. Add an `OutlinedButton.icon(icon: Icons.send, label: Text('Open our Telegram channel'))` that opens
`PublicConfig.telegramChannelUrl` (already loaded in other screens; `publicConfig()` needs no login). Also after
`code_sent` add a "Send a new code" text button so a student whose email never arrived is not stuck.

**B6. Back from forgot password. Low.** `:263` uses `context.go('/login')` (fine), but the screen has no app bar
back arrow; add a plain `AppBar` with a back arrow so the visual back matches the Android back.

### Onboarding (`screens/onboarding/onboarding_screen.dart`)

**C1. Spinner forever on the subjects step. High** (see A3).

**C2. Four steps before any content. Medium.** `:29` steps = stream, subjects, exam date, daily goal (plus grade
already asked at signup). The exam date is the same national date for everyone and the daily goal has a fine
default (30). Change: keep stream and subjects; pre-fill the exam date with the announced ESSLCE date (from
`publicConfig`, new field) and show it on the subjects step as one line "Your exam: 15 June 2027 (change later in
Profile)"; drop the daily goal step (keep it in Profile). The last button becomes "Start practising".

**C3. Jargon on the stream step. Low.** `:139` "Grade 11 splits into two streams. Pick yours." Change to "Are
you in Natural Science or Social Science?"

**C4. Android back exits the app. High** (see A1).

**C5. After onboarding, nothing invites the student to connect Telegram. Medium.** Add an optional final card
(not a required step): "Get daily questions and password reset codes on Telegram." Buttons: "Connect Telegram"
and "Not now". See the button list at the end.

### Home tab (`screens/home/home_screens.dart`)

**D1. No single obvious main action. Medium.** `:90-148`. The screen shows greeting, review cards, a plan card,
six tiles of equal weight and a readiness card. A first-time student does not know which to tap.
Change: directly under the greeting, a large filled button (full width, 56dp tall):
- Grade 12: "Practise past exam questions" → `examPath('national', <first selected subject>)`, or the Exams tab
  if no subject is selected.
- Grade 9-11: "Practise textbook questions" → `/practice/<first selected subject>`.
- If a review is due, the button becomes "Review N questions now" (replacing the separate review cards).

**D2. Empty plan message is a dead end. Medium.** `:119-120` "Set your exam date and subjects in your profile to
get a weekly plan." No button. Add a text button "Set it now" that goes to `/profile` (or opens the date picker
directly). Also the "Full week" button only appears when a plan exists, which is fine.

**D3. Tile labels. Low.** `:138-143`. "Ask a question / From your textbooks" → "Ask a question / Get an answer
from your textbook". "Progress / Accuracy and weak units" → "My progress / See what to study next". The
"Subscription / Plans and referrals" tile for a free student → "Get Premium / Unlimited explanations"; for a
subscriber → "Premium / Active until <date>".

**D4. Task row tap target. Low.** `:183-198`: the checkbox and the label do different things (tick vs open).
Low-tech students tap the label to tick it. Add a hint once under the plan: "Tap a task to start it. Tick the box
when you finish."

**D5. Streak chip with no meaning. Low.** `:99-100` shows "🔥 3 days" with no label. Change to "3-day streak".

### Bottom navigation (`router.dart:104-114`)

**E1. Tab names do not say what is inside. Medium.** "Practice" (textbook questions) and "Exams" (past national
exams) sound the same to a new student; "Ranks" is unclear. Change labels: "Home", "Textbook", "Past exams",
"Leaders", "Profile" ("Top students" would be clearer but is too long for five tabs on a 360dp bar). Keep icons. Change the Practice screen title
from "Grade 9 practice" to "Textbook questions · Grade 9" and the Exams screen title from "Grade 12 exams" to
"Past national exams".

**E2. Back on tabs exits the app. High** (see A1).

### Exams: sections, subjects, mode, papers, cover (`screens/esslce/esslce_screens.dart`)

**F1. Too many steps to a mock exam, and the mode screen has five choices. Medium.** `:24-41` sections, `:43-67`
subjects, `:89-160` mode (Practice, Review what you got wrong, Practice by topic, Mock exam, Diagnostic test),
`:183-208` papers, `:210-253` cover. Change:
- On the mode screen, make "Practice" a filled primary button at the top and the others plain list rows under a
  small heading "Other ways to practise".
- Rename "Diagnostic test / A short test across topics to see where you stand." → "Quick check / 20 questions
  from many topics to find your weak areas." ("diagnostic" is not common English for these students.)
- Rename "Mock exam / A full paper, timed, with results at the end." → "Full exam (timed) / Like the real exam:
  answer everything, see your score at the end."
- Rename "Practice by topic / Pick a unit, then practice its questions from every paper in this section." →
  "Practise one unit / Choose a unit from your textbook."
- Rename "YOUR SKILLS" / "SKILLS" (`:148`, `:287`) → "Question types".

**F2. Section descriptions use agency names and jargon. Low.** `models.dart:184-188`: "set by EAES", "EAES
trial exams". Change to: national → "Real Grade 12 national exams from past years."; model → "Practice exams
made by schools and education bureaus, in the national exam style."; pilot → "Trial exams given by the
national exam office before the real exam."

**F3. Papers screen subtitles. Low.** `:199-202` "60 questions · 120 min" is fine; add the exam year in plain
form if the title does not already have it.

**F4. Cover screen. Low.** `:241` "Answer every question, then submit to see your score and every answer with
its explanation." Add a second line that tells them about the timer and Back: "The timer keeps running. Do not
press Back: it ends the exam." (until A1 is done, this is the only protection).

**F5. Empty states do not say what to do. Low.** `:53`, `:194`, `:270`, `:476`: "No papers ready for a mock
exam yet" etc. Add a subtitle and a button: "Try Practice instead" → mode screen.

### Exam session behaviour (`esslce_screens.dart:309-582`; layout out of scope)

**G1. Back loses the exam. High** (A1).

**G2. Picking an answer jumps to the next question at once (exam and diagnostic). Medium.** `:399-401`. The
student cannot see which option they picked before it moves on, and a mistaken tap is easy to miss. Input for
the new layout: stay on the question after a pick, highlight the pick, and let the student move with "Next".

**G3. The submit count looks like a score. Low.** `:550` "Submit (12/60)". Students read this as 12 correct.
Change to "Submit · 12 of 60 answered".

**G4. Unanswered-question dialog. Low.** `:428` "3 question(s) are still unanswered." → "You have not answered
3 questions. Submit anyway?" Buttons "Go back" / "Submit".

**G5. A failed pick in exam mode keeps the highlight. Medium.** `:403-407`: when `api.esslce.answer` fails
(offline), `picks[index]` is kept, so the grid and the counter show the question as answered, but the server
never received it and the summary will not include it. Change: remove `picks[index]` on failure (as practice
mode does with `chosen`) and show "Not saved: no connection. Tap your answer again."

**G6. Timer turns red only. Low.** `:461`. Add a one-time snackbar at 5 minutes left: "5 minutes left."

### Exam summary (`esslce_screens.dart:584-652`)

**H1. No next step after the result. Medium.** Only "Done" (`:648`). Add, above Done, for exam/diagnostic with
wrong answers: filled "Practise the ones I got wrong" → `examPath(kind, subject, '/session?mode=practice&incorrectOnly=1')`.
Also the result line `:606` "Mock exam complete · 63%" → "Full exam finished · 63% correct".

**H2. Answers list rows. Low.** `:628` "Question 14" with a one-line stem; fine. Make the wrong answers sort
first, or add a filter chip "Show only wrong answers".

### Textbook practice (`screens/practice/practice_screens.dart`)

**I1. The session never ends. Medium.** `:115-122`: after each batch of 5 a new batch loads automatically; there
is no finish point or summary, only "N correct" in the app bar (`:143`). Low-tech students do not know when they
are "done". Change: after every 10 answers show a short summary card in place of the next question: "You answered
10 questions. 7 correct." Buttons "Keep going" (filled) and "Finish".

**I2. App bar counter. Low.** `:143` "3 correct" → "3 of 5 correct".

**I3. Units screen. Low.** `:53-57` "Mixed practice (all units)" → "Practise all units (mixed)". The unit list
has no empty state (`:52`); add `EmptyState('No questions for this subject yet')`.

**I4. Report reasons. Low.** `:128` OK. After reporting, the button says "Thanks, we will check it" (fine).

### My mistakes and My progress (`practice_screens.dart:207-485`)

**J1. Spinner forever offline. High** (A3).

**J2. Wrong default for Grade 9-11. Medium.** `:252` and `:369` default `source = 'national'`. A Grade 9 student
opens My mistakes and sees an ESSLCE tab with "No mistakes here yet", although they have textbook mistakes.
Change: default to `'practice'` when `grade < 12`; for Grade 12, default to the source with the most recent
attempts (or keep `national`).

**J3. Four-way switch with jargon. Medium.** `:220-225` "ESSLCE / Model / Pilot / Textbook" is dense on 360dp and
uses "ESSLCE". Change to a dropdown labelled "Questions from" with items "Textbook", "Past national exams",
"Model exams", "Pilot exams"; put Textbook first.

**J4. Empty mistakes state could encourage. Low.** `:312` "No mistakes here yet" → title "No mistakes yet",
subtitle "Wrong answers from practice will appear here so you can try them again."

**J5. Progress labels. Low.** `:448-449` "answered" / "correct" fine; "LAST DAYS" (`:454`) → "Last 14 days";
"BY TOPIC" → "By unit (weakest first)".

### Readiness card (`practice_screens.dart:522-550`)

**K1. "Exam readiness" and "projected" percentages are unclear. Low.** Change title to "Your expected exam
score" and add one muted line: "Based on your answers so far. It gets more accurate as you practise."

### Ask a question (`home_screens.dart:264-383`)

**L1. Subject must be picked every time. Low.** `:290` resets `subject = null`. Pre-select the student's first
selected subject.

**L2. Loading text. Low.** `:349` "Working…" → "Finding the answer…". The stage text from the server (`:353`)
should be checked for technical words.

**L3. Answer citations. Low.** `:366` "Read more in" fine.

**L4. Free answers left. Medium.** For free students show under the button: "You have 3 free answers left." (from
`payments.entitlement()`), so the paywall is not a surprise.

### Study notes (`home_screens.dart:385-494`)

**M1. No empty state. Low.** `:394` and `:412` show a blank page when the list is empty. Add
`EmptyState('No notes for this grade yet')`.

**M2. Long wait with no time hint. Low.** `:463` "Preparing your notes…" → "Preparing your notes. The first time
can take up to a minute."

### Study plan (`home_screens.dart:201-262`)

**N1. Red shortfall message sounds like an error. Low.** `:223` "Your daily goal is N minutes short of covering
everything. Consider studying a little longer each day." in red. Change colour to amber and wording to "To finish
everything before the exam, study about N more minutes a day." with a text button "Change daily goal".

### Subscription and payment (`screens/account/account_screens.dart:64-283`)

**O1. Payment page is one paragraph with no steps and no receiver name. High.** `:254-258`. Change to numbered
steps with large text:
1. "Send 300 ETB by Telebirr or CBE." Under it, two cards each with the bank logo (the owner is adding Telebirr
   and CBE logos to the app folder), the number in large selectable text, a "Copy" button, and the line "Name:
   Dawit Mekonnen Kassa" (the owner asked that this name be shown so students can check they are paying the right
   person).
2. "Take a screenshot of the payment message."
3. "Type the transaction number and add the screenshot below."
- Rename "Transaction ID from your receipt" (`:263`) → "Transaction number (for example FT23...)" with a helper
  "It is in the SMS or receipt from Telebirr or CBE."
- Rename buttons "Gallery" / "Camera" (`:273-275`) → "Choose screenshot" / "Take photo".
- After a successful submission, "Done" pops back; on `completed` show "Premium is active until <date>".

**O2. Plan wording. Medium.** `:89` "Free plan" / "Subscribed"; `:95` "N of M free AI explanations used"; `:97`
"Subscribe for a year". The bot says "free previews", the web says something else. Use one name everywhere:
"Premium". Change to "Free plan · 3 of 10 free answers used" and button "Get Premium (1 year)".

**O3. Referral section is long and shows raw statuses. Low.** `:150-154` prints `amount · method · status` raw
(for example "100 ETB · telebirr · pending"). Map status to "Waiting", "Paid", "Not approved".

**O4. Dates in ISO form. Low.** `:93` "Active until 2027-06-15" → format with `MaterialLocalizations.formatMediumDate`.

### Profile (`account_screens.dart:285-466`)

**P1. Log out has no confirmation. Medium.** `:403`. A mistaken tap logs out a student who may not remember the
password. Add a dialog: "Log out? You will need your email and password to log in again." Buttons "Cancel" /
"Log out".

**P2. Telegram items are hidden at the bottom and do not say why they matter. Medium.** `:390-399`. Move them to
a "Telegram" card right under the name. Labels: "Connect the Telegram bot" with subtitle "Daily questions,
reminders and password reset codes" (when not linked) or "Telegram bot connected ✓" (linked); "Join the daily
challenge group"; "Follow our channel".

**P3. "Study tips from the Telegram bot" switch does nothing when Telegram is not linked. Low.** `:371-382`.
Show it only when `telegramLinked`; otherwise show the "Connect the Telegram bot" row in its place.

**P4. Exam date shown as ISO. Low.** `:346` "2027-06-15" → formatted date.

**P5. "Change subjects" is under MORE. Low.** `:389`. Move it into STUDY SETTINGS next to Stream.

### Delete account (`account_screens.dart:468-511`)

Clear and safe (warning text, password confirmation, red button). One change, **Low**: add "If you paid for
Premium, the remaining time is lost." to the warning.

### Leaderboard / Ranks (`account_screens.dart:20-62`)

**Q1. Empty state mentions the Telegram group with no button. Medium.** `:27`. Add a button "Join the group"
opening `profile.privateGroupUrl`.

**Q2. Score format. Low.** `:57` "45/60" → "45 correct of 60". Tab "Most consistent" → "Most days studied".

---

## Telegram bot

### Menus and start

**R1. No way to sign up; Login wording is out of date. High.** `menu.py:64-67`, `menu.py:149-153`,
`handlers/auth_handler.py:35`, `:28-31`.
- The logged-out keyboard has "🔐 Login" and "🆘 Help" only. A student without an account taps Login, types an
  email, types a password and gets "Login failed". The only mention of signing up is inside the usage text for
  a typed `/login` with wrong arguments.
- The login prompt says "If you signed up with a phone number, send that." Signup is email-only now.
- Change:
  - Logged-out keyboard: `[("🔐 Log in", "login"), ("✨ Create account", "signup")]`, `[("📱 Get the app",
    "app"), ("🆘 Help", "help")]`. "Create account" replies with a URL button to `<WEB_APP_URL>/signup`; "Get the
    app" replies with a URL button to the Play Store / APK page.
  - Welcome text (`menu.py:149-153`): "Welcome to Ethiopian Student Helper. Practise real Grade 12 exam questions
    and textbook questions here in Telegram.\n\nNew here? Tap ✨ Create account.\nAlready have an account (in the
    app or website)? Tap 🔐 Log in."
  - Login prompt: "Type the email you used to sign up."
  - Login failure (`auth_handler.py:70-72`): "That email and password did not match. Tap 🔐 Log in to try again.
    Forgot your password? Reset it in the app or website: <link>." with an inline URL button "Reset password".
  - Changing the label also needs `LABEL_ACTIONS` updated; old labels typed from old keyboards should still map
    (old keyboards persist on phones until the next `send_keyboard`, so keep the old label strings in
    `LABEL_ACTIONS` until every user has received the new keyboard).

**R2. Main-menu labels do not match what they open. Medium.** `menu.py:68-73`.
- "🎓 ESSLCE past papers" opens a choice of ESSLCE, Model and Pilot (`esslce_flow.py:47-51`). Rename "🎓 Grade 12
  exams".
- "❓ Ask the textbook" and "📷 Exam question" both ask for grade then subject then a question. Rename to "❓ Ask
  about a topic" and "📷 Solve a question (photo or text)". Their first message should say what each does:
  "Type any question about your textbook, like: What is photosynthesis?" and "Send a photo or the text of an
  exam question and I will solve it step by step."

**R3. Help is thin and links are bare text. Medium.** `menu.py:161-168`. Rewrite with one line per main button
and inline URL buttons (not raw links): "📣 Our channel", "👥 Daily challenge group", "📱 Get the app", "💬
Contact support".

**R4. Photo sent at the wrong time is ignored silently. Medium.** `handlers/payment_handler.py:97-101` and the
exam photo handler both return without a reply when no flow is waiting. A student who sends a receipt photo
straight away (the most natural thing) gets no answer. Add a final photo handler (a later group) that replies
when neither handler used the photo: "Got your photo. What is it?" with buttons "📤 It's a payment receipt"
(starts the receipt flow and keeps the photo, asking only for the transaction number) and "📷 It's an exam
question" (starts the solve flow).

### Practice (`practice_flow.py`, `handlers/practice_handler.py`)

**S1. Asks the grade every time. Medium.** `practice_flow.py:62-68`. The account has a grade
(`api_client.profile`). Start directly at "Grade 10: choose a subject" with a last row "Change grade". Same for
Ask (`explain_handler.py:46-48`) and Solve (`exam_handler.py:51-53`): offer the profile grade first.

**S2. Question header shows internal labels. Low.** `practice_flow.py:189-190` adds `difficulty` ("medium") and
`· Grade 10 ·`. Shorten to "Question 3 · Biology · Unit 2". Progress shows raw level words
(`:313` "(weak, 4 answered)") → "needs work" / "good" / "strong".

**S3. Feedback message can be very long. Medium.** `practice_flow.py:233-237` and `esslce_flow.py` feedback:
question (500) + 4 options (800) + explanation (1200) + why-wrong (900) can reach about 3,400 characters, a wall
of text on a 5-inch screen. Change: in feedback, do not repeat the full question; show the verdict, the correct
option, and the first 400 characters of the explanation, with an inline button "📖 Full explanation".

**S4. "Stop" sits right under A-D. Medium.** `practice_flow.py:202`, `esslce_flow.py:439`. Move "■ Stop" into
the row with "Next question" only (after answering), or rename to "■ End practice" and put it on its own row
below "⚠ Report". In full-exam mode see T1.

**S5. Finished screens have no buttons. Low.** `practice_flow.py:285-291`, `esslce_flow.py:692-694` say "Tap 📝
Practice to continue" but give no button. Add inline buttons "▶ Practise again" (same subject) and "📊 My
progress".

### Grade 12 exams (`esslce_flow.py`, `handlers/esslce_handler.py`)

**T1. "Stop" ends a full exam at once with no confirmation. High.** `esslce_flow.py:686-690`: in exam mode one
tap of "■ Stop" (placed directly under the A-D buttons) shows the final result. A mistaken tap ends the exam.
Change: in exam and diagnostic mode, "■ Stop" first edits the message to "End the exam now? You answered 23 of
60." with buttons "Continue exam" and "End and see my score".

**T2. Practice sub-menu has 8 buttons and jargon. Medium.** `esslce_flow.py:133-143`. Reduce to the four most
used: "▶ Start (mixed questions)", "📅 Choose a year", "📚 Choose a unit", "❌ My wrong answers". Move "Pick a
skill", "Due for review today" and "My Progress" under a "More…" button. Rename "🎯 Pick a skill" → "Question
type"; "🔁 Due for review today" → "Questions to review today".

**T3. "Diagnostic" and "Item". Low.** `esslce_flow.py:62` "📋 Take a Diagnostic Test" → "🔎 Quick check (find
weak areas)". "Item 14" (`:402`, `:655`, `:678`) → "Question 14".

**T4. Exam summary gives no way to learn from it. Medium.** `esslce_flow.py:646-656` lists "✅ Item 1 … ❌ Item
60" (up to 60 lines) and only "‹ Choose another subject". Change: show the score, then only the wrong question
numbers on one line ("Wrong: 3, 7, 12, …"), and buttons "📖 Review my wrong answers" (starts practice with
`incorrect_only`) and "🏠 Main menu".

**T5. Error after a timeout points to the wrong button for model/pilot. Low.** `esslce_handler.py:24` says "Tap
🎓 ESSLCE past papers"; update with R2's new label.

### Account, payment, reminders

**U1. Subscribe text has no receiver name and the status/paywall messages have no button. High.**
`payment_handler.py:34-46`, `:69-72`, `esslce_handler.py:41-42`, `explain_handler.py:154-155`.
- Add "Name: Dawit Mekonnen Kassa" under the Telebirr and CBE lines (requested by the owner).
- Status (free) and every 402 reply: add an inline button "⭐ Get Premium" (`callback_data="m|subscribe"`)
  instead of telling the student to navigate "👤 Account → 🛒 Subscribe".
- "free previews" → "free answers" (same word as the app, see O2).
- Shorten: "Most receipts are verified automatically within seconds; if the photo isn't clear enough to read, an
  admin will check it manually instead." → "We check most receipts in a few seconds. If the photo is unclear, a
  person checks it, usually the same day."

**U2. Reminder times are ambiguous for Ethiopian time. Medium.** `handlers/reminder_handler.py:7-13`: buttons
"6:00", "7:00", "18:00", "20:00" and confirmation "at 18:00 (Africa/Addis_Ababa)" (`reminders.py:29-30`). Many
students read time in the Ethiopian clock (6:00 European = 12:00 Ethiopian) and do not use 24-hour time. Change
button labels to "6 AM (morning)", "7 AM (morning)", "6 PM (evening)", "8 PM (evening)" and the confirmation to
"I'll remind you every day at 6 PM (Ethiopia time)". Keep the callback data unchanged.

**U3. Account sub-menu. Low.** `menu.py:76-81` "💳 My status" → "💳 My plan"; "🌙 Today's group practice" →
"🌙 Today's group questions".

**U4. After login, the group link is shown only with the trial gift. Low.** `auth_handler.py:81-88`. Show the
group and channel as URL buttons on every successful login message.

---

## Where Premium, Telegram group/channel and "connect the bot" buttons would help

Use URL buttons in the bot (`InlineKeyboardButton(text, url=...)`), never raw links. In the app, open links with
`launchUrl(..., mode: LaunchMode.externalApplication)` as Profile already does. Show Premium buttons only to free
students and "Connect bot" only when `profile.telegramLinked` is false.

### (a) Subscribe to Premium

| Where | Exact place | Button |
|---|---|---|
| App, Home | `home_screens.dart`, a card right after the greeting row (after line 101), free students only | "⭐ Get Premium: unlimited answers and explanations" → `/subscribe` |
| App, Home tile | `home_screens.dart:143` | Label "Get Premium" (free) / "Premium" (subscriber) |
| App, every paywall | `esslce_screens.dart:795-804` (`PaywallNote`), used by Ask, Notes, Explain more, Ask about this question | Keep the button, rename "Subscribe" → "Get Premium"; fix message (A2) |
| App, Ask a question | `home_screens.dart:349`, under "Get answer", free students | Text "3 free answers left" + text button "Get Premium" |
| App, Profile | `account_screens.dart:309-318`, under the name and email | Chip/button "Free plan · Get Premium" or "Premium until <date>" |
| App, exam summary | `esslce_screens.dart:612`, under the score card, free students | "Get Premium to ask about any wrong answer" |
| App, Subscription | `account_screens.dart:97` | Rename "Subscribe for a year" → "Get Premium (1 year)" |
| Bot, main keyboard | `menu.py:72` row 4 | Add "⭐ Premium" next to "👤 Account" |
| Bot, status | `payment_handler.py:69-72` | Inline "⭐ Get Premium" |
| Bot, every 402 reply | `esslce_handler.py:41-42`, `explain_handler.py:154-155` | Inline "⭐ Get Premium" |
| Bot, trial gift | `auth_handler.py:81-88` | Inline "⭐ Get Premium" (so they know where to go when the trial ends) |
| Bot, exam/diagnostic summary | `esslce_flow.py:656`, `:681-684` | Inline "⭐ Get Premium" for free students |

### (b) Join the Telegram group / channel

| Where | Exact place | Button |
|---|---|---|
| App, Ranks empty state | `account_screens.dart:27` | "Join the daily challenge group" → `privateGroupUrl` |
| App, Ranks (not empty) | `account_screens.dart:30`, a card above the list | "Compete live every evening: Join the group" |
| App, Home | `home_screens.dart`, after the Today's plan card (after line 128) | Card "Daily challenge on Telegram, every evening" + "Join the group" |
| App, Profile | `account_screens.dart:390-399` | Move into a "Telegram" card at the top (P2) |
| App, Forgot password | `auth_screens.dart:219-221` | "Open our Telegram channel" for support (B5) |
| App, practice/exam finish | `esslce_screens.dart:648`, `practice_screens.dart` summary from I1 | Secondary "Share your score in the group" |
| Bot, Help | `menu.py:161-168` | URL buttons "📣 Our channel", "👥 Daily challenge group" |
| Bot, every successful login | `auth_handler.py:91-98` | URL buttons channel + group (U4) |
| Bot, session finished | `practice_flow.py:285-291`, `esslce_flow.py:692-694` | "👥 Join today's group challenge" |
| Bot, welcome (logged out) | `menu.py:149-153` | URL button "📣 Our channel" so visitors see content before signing up |

### (c) Connect the Telegram bot

| Where | Exact place | Button |
|---|---|---|
| App, end of onboarding | `onboarding_screen.dart`, optional card after the last step (C5) | "Connect Telegram" / "Not now" |
| App, Home | `home_screens.dart`, dismissible card under the plan, only when not linked | "Get daily questions on Telegram: Connect" |
| App, Profile | `account_screens.dart:392-397`, replacing the tips switch when not linked (P3) | "Connect the Telegram bot" |
| App, Signup | `auth_screens.dart:157` helper text | Mention "You can also get reset codes on Telegram after you connect it." (no button: not logged in yet) |
| App, Study plan | `home_screens.dart:217`, top of the list | "Get a daily reminder on Telegram" → bot |
| Bot side | `menu.py:64-67` | Rename "🔐 Login" → "🔐 Log in" with welcome text saying this connects the chat to the app account |

Design note for (c): today the bot link is a plain `TELEGRAM_BOT_URL` (`backend/api/routes_auth.py:351,415`) and
`start_command` ignores arguments (`menu.py:156-158`). After tapping "Connect", the student must type their email
and password again inside Telegram, which many will fail. Better: the app requests a one-time link code from the
backend and opens `https://t.me/<bot>?start=link_<code>`; `start_command` reads `context.args[0]`, calls a
backend endpoint that links the Telegram user to that account, and replies "Connected to <name>'s account ✓".
This needs a new backend endpoint and a bot change; it is the correct fix, but larger than adding a button. The
button alone (opening the plain bot URL) is the minimal version; ask the owner which scope to build.

---

## Things that already work well (keep them)

- Theme sets 48dp minimum height on filled and outlined buttons (`ui/theme.dart:26-38`); option rows are large
  and full width.
- The shared `OfflineError` message "No connection. Check your internet and try again." is plain and correct.
- Delete account flow is clear and safe.
- The bot has a persistent reply keyboard, so the main menu is always one tap away, and a tapped menu button
  cancels any half-finished typed input (`menu.py:138-145`).
- Bot errors that time out are caught and always end with a next step (`esslce_handler.py:20-24`).

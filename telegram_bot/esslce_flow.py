"""Grade-12 ESSLCE past-exam practice. Mirrors practice_flow.py's shape (Screen/FlowError, a stateful
session held in context.user_data, a short callback_data prefix dispatched in .handle()) - a DIFFERENT
content type from QuizQuestion practice (see esh-system-boundaries in project memory), so its own flow,
but reusing the plain presentation helpers (Screen, FlowError, clip, pretty_subject) rather than
duplicating them.

The backend endpoint (/v1/esslce/answer) always grades immediately and returns the full result - "practice,
one question at a time" vs "full exam, results only at the end" is decided ENTIRELY here: in exam mode,
on_answer silently records the already-returned grading into exam_results instead of showing it, until the
whole paper is done.
"""

from telegram_bot.practice_flow import (
    SHORT_EXPLANATION,
    FlowError,
    Screen,
    clip,
    pretty_subject,
    why_wrong_button,
    why_wrong_text,
)

LETTERS = ("A", "B", "C", "D")
BATCH = 5
# The exam sections, in list order, with the names students see. A session works inside one section: every
# backend read sends its kind, so ESSLCE (national), model and pilot exams are never mixed.
EXAM_SECTIONS = {"national": "Past national exams", "model": "Model exams", "pilot": "Pilot exams"}


class EsslceSession:
    def __init__(self, api, user_id: int):
        self.api, self.user_id = api, user_id
        self.kind = None  # the exam section: a key of EXAM_SECTIONS, chosen first
        self.mode = None  # "practice" | "exam" | "diagnostic"
        self.subjects, self.papers = [], []
        self.subject = None
        self.paper_id = None  # set only when scoped to one specific year (exam mode, or practice "pick a year")
        self.paper_title = None
        self.units: list = []
        self.unit = self.unit_grade = None  # set only when scoped to one unit (practice "pick a unit")
        self.skills: list = []
        self.skill = None  # set only when scoped to one skill strand (practice "pick a skill" - English/SAT)
        self.incorrect_only = False  # set only in practice "review my mistakes"
        self.review_due = False  # set only in practice "due for review" (spaced review)
        self._recommendation = None  # the weakest-area suggestion shown by _progress_screen, if any
        self.asking_question_id = None  # set only while mid-conversation in "Ask about this" chat
        self.feedback = None  # the answer on screen, for its "Full explanation" and "Why did X look right?" buttons
        self.chat_history: list = []  # [{"role": "user"|"assistant", "content": str}], capped, client-held
        self.queue, self.current = [], None
        self.answered_ids: set[int] = set()
        self.answered = self.correct = 0
        self.exam_results: list[dict] = []  # exam mode only: accumulated grading, revealed at the end

    # ---- entry -----------------------------------------------------------------------------------------------
    def start(self) -> Screen:
        return Screen(
            "Grade 12 exams — which exams do you want to practice?",
            [[(label, f"esk|{kind}")] for kind, label in EXAM_SECTIONS.items()],
        )

    def on_section(self, kind: str) -> Screen:
        if kind not in EXAM_SECTIONS:
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        self.kind = kind
        return Screen(
            f"{EXAM_SECTIONS[kind]}: how do you want to practise?",
            [
                [("▶ Practise (answer shown after each question)", "em|practice")],
                [("📝 Full exam (score at the end)", "em|exam")],
                [("🔎 Quick check (find weak areas)", "em|diagnostic")],
                [("‹ Back", "esk|back")],
            ],
        )

    def handle(self, data: str):
        """Dispatch one button press. Returns a Screen, or None to ignore (e.g. a double tap)."""
        kind, *rest = data.split("|")
        if kind == "esk" and rest:
            return self.start() if rest[0] == "back" else self.on_section(rest[0])
        # Menu and question-loop buttons read the session's section; without one the session is stale. The
        # explain, ask and why-wrong buttons work on one question id and need no section (exam_handler.py and
        # mass_challenge.py open a fresh session just for them).
        if kind in ("em", "es", "ep", "epc", "eu", "ek", "er", "en", "eag", "erv") and self.kind is None:
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        if kind == "em" and rest:
            return self.on_mode(rest[0])
        if kind == "es" and rest:
            return self.on_subject(int(rest[0]))
        if kind == "ep" and rest:
            return self.on_paper(int(rest[0]))
        if kind == "epc" and rest:
            return self.on_practice_choice(rest[0])
        if kind == "eu" and rest:
            return self.on_unit(int(rest[0]))
        if kind == "ek" and rest:
            return self.on_skill(int(rest[0]))
        if kind == "er":
            return self.on_recommendation()
        if kind == "ea" and len(rest) == 2:
            return self.on_answer(int(rest[0]), int(rest[1]))
        if kind == "en":
            return self.on_next()
        if kind == "ex":
            return self.on_stop()
        if kind == "exy":
            return self.on_stop(confirmed=True)
        if kind == "exc":
            return self.on_continue_exam()
        if kind == "eag":
            return self.on_again()
        if kind == "erv":
            return self.on_review_wrong()
        if kind == "ef" and rest:
            return self.on_full_explanation(int(rest[0]))
        if kind == "ee" and rest:
            return self.on_elaborate(int(rest[0]))
        if kind == "eq" and rest:
            return self.on_ask_start(int(rest[0]))
        if kind == "ew" and len(rest) == 2:
            return self.on_why_wrong(int(rest[0]), int(rest[1]))
        raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")

    # ---- menus -----------------------------------------------------------------------------------------------
    def on_mode(self, mode: str) -> Screen:
        self.mode = mode
        self.paper_id = self.paper_title = None  # a fresh mode choice starts fresh, no stale paper carried over
        self.unit = self.unit_grade = None
        self.skill = None
        self.incorrect_only = False
        self.review_due = False
        self._recommendation = None
        self.subjects = self.api.esslce_subjects(self.user_id, self.kind)["subjects"]
        if not self.subjects:
            return Screen(
                f"There are no {EXAM_SECTIONS[self.kind].lower()} ready for students yet.",
                [[("‹ Back", f"esk|{self.kind}")]],
            )
        rows = [
            [(f"{pretty_subject(s['subject'])} ({s['questions']})", f"es|{i}")]
            for i, s in enumerate(self.subjects)
        ]
        rows.append([("‹ Back", f"esk|{self.kind}")])
        return Screen(f"{EXAM_SECTIONS[self.kind]}: choose a subject", rows)

    def on_subject(self, index: int) -> Screen:
        if not 0 <= index < len(self.subjects):
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        self.subject = self.subjects[index]["subject"]
        if self.mode == "practice":
            return self._practice_menu()
        if self.mode == "diagnostic":
            return self._start_diagnostic()
        # exam mode: a full exam is always exactly one specific paper
        return self._papers_screen(back="em|exam")

    def _practice_menu(self) -> Screen:
        """The four most used ways to practise a subject; the others are under "More…"."""
        return Screen(
            f"{pretty_subject(self.subject)}: how do you want to practise?",
            [
                [("▶ Start (mixed questions)", "epc|mixed")],
                [("📅 Choose a year", "epc|year")],
                [("📚 Choose a unit", "epc|unit")],
                [("❌ My wrong answers", "epc|incorrect")],
                [("More…", "epc|more")],
                [("‹ Back", "em|practice")],
            ],
        )

    def _more_menu(self) -> Screen:
        return Screen(
            f"{pretty_subject(self.subject)}: more ways to practise",
            [
                [("🎯 Question type", "epc|skill")],
                [("🔁 Questions to review today", "epc|review")],
                [("📊 My progress", "epc|progress")],
                [("‹ Back", "epc|menu")],
            ],
        )

    def _start_diagnostic(self) -> Screen:
        res = self.api.esslce_diagnostic(self.user_id, self.kind, self.subject)
        self.queue = res["questions"]
        self.current = None
        self.exam_results = []
        self.answered = self.correct = 0
        if not self.queue:
            return Screen(
                f"No {pretty_subject(self.subject)} questions are ready for a diagnostic yet.",
                [[("‹ Back", "em|diagnostic")]],
            )
        return self._question_screen()

    def on_practice_choice(self, choice: str) -> Screen:
        if self.subject is None:
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        if choice == "menu":
            return self._practice_menu()
        if choice == "more":
            return self._more_menu()
        if choice == "year":
            self.unit = self.unit_grade = None
            self.skill = None
            self.incorrect_only = False
            self.review_due = False
            return self._papers_screen(back="epc|menu")
        if choice == "unit":
            self.paper_id = self.paper_title = None
            self.skill = None
            self.incorrect_only = False
            self.review_due = False
            return self._units_screen()
        if choice == "skill":
            self.paper_id = self.paper_title = None
            self.unit = self.unit_grade = None
            self.incorrect_only = False
            self.review_due = False
            return self._skills_screen()
        if choice == "progress":
            self.paper_id = self.paper_title = None
            return self._progress_screen()
        if choice == "review":
            self.paper_id = self.paper_title = None
            self.unit = self.unit_grade = None
            self.skill = None
            self.incorrect_only = False
            self.review_due = True
            self.queue, self.current = [], None
            self._refill()
            if not self.queue:
                return Screen(
                    "Nothing due for review in this subject today. Questions you get wrong come back "
                    "after 1, 3 and 7 days until you've got them right three times in a row.",
                    [[("‹ Back", "epc|menu")]],
                )
            return self._question_screen()
        if choice == "incorrect":
            self.paper_id = self.paper_title = None
            self.unit = self.unit_grade = None
            self.skill = None
            self.incorrect_only = True
            self.queue, self.current = [], None
            self._refill()
            if not self.queue:
                return Screen(
                    "No wrong answers to review in this subject yet. Either you have not practised it, or "
                    "you got everything right so far.",
                    [[("‹ Back", "epc|menu")]],
                )
            return self._question_screen()
        # "mixed": reset any year/unit/skill/incorrect-only previously chosen (e.g. from an earlier
        # exam-mode or scoped run in this same session) so on_next's empty-queue check doesn't mistake
        # this for a scoped queue
        self.paper_id = self.paper_title = None
        self.unit = self.unit_grade = None
        self.skill = None
        self.incorrect_only = False
        self.review_due = False
        self.queue, self.current = [], None
        self._refill()
        if not self.queue:
            return Screen(
                "There are no new questions in that subject right now.",
                [[("‹ Back", "epc|menu")]],
            )
        return self._question_screen()

    def _papers_screen(self, back: str) -> Screen:
        """The papers of this subject in the session's section; ep|<index into self.papers> picks one."""
        self.papers = self.api.esslce_papers(self.user_id, self.kind, self.subject)["papers"]
        if not self.papers:
            return Screen(f"No {pretty_subject(self.subject)} papers are ready yet.", [[("‹ Back", back)]])
        rows = [
            [(f"{clip(p['title'], 52)} ({p['ready_for_students']})", f"ep|{i}")]
            for i, p in enumerate(self.papers)
        ]
        rows.append([("‹ Back", back)])
        return Screen(f"{pretty_subject(self.subject)} {EXAM_SECTIONS[self.kind].lower()}: choose a paper", rows)

    def _units_screen(self) -> Screen:
        self.units = self.api.esslce_units(self.user_id, self.kind, self.subject)["units"]
        if not self.units:
            return Screen(
                f"No {pretty_subject(self.subject)} questions are tagged to a unit yet.",
                [[("‹ Back", "epc|menu")]],
            )
        rows = [
            [(f"Grade {u['grade']} · {clip(u['unit'], 40)} ({u['questions']})", f"eu|{i}")]
            for i, u in enumerate(self.units)
        ]
        return Screen(
            f"{pretty_subject(self.subject)}: choose a unit", rows + [[("‹ Back", "epc|menu")]]
        )

    def on_unit(self, index: int) -> Screen:
        if not 0 <= index < len(self.units):
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        u = self.units[index]
        self.unit, self.unit_grade = u["unit"], u["grade"]
        self.skill = None
        self.incorrect_only = False
        self.review_due = False
        self.queue, self.current = [], None
        self._refill()
        if not self.queue:
            return Screen(
                "There are no new questions in that unit right now.",
                [[("‹ Back", "epc|menu")]],
            )
        return self._question_screen()

    def _skills_screen(self) -> Screen:
        self.skills = self.api.esslce_skills(self.user_id, self.kind, self.subject)["skills"]
        if not self.skills:
            return Screen(
                f"{pretty_subject(self.subject)} has no question types to choose from.",
                [[("‹ Back", "epc|menu")]],
            )
        rows = [
            [(f"{s['skill']} ({s['questions']})", f"ek|{i}")] for i, s in enumerate(self.skills)
        ]
        return Screen(
            f"{pretty_subject(self.subject)}: choose a question type", rows + [[("‹ Back", "epc|menu")]]
        )

    def on_skill(self, index: int) -> Screen:
        if not 0 <= index < len(self.skills):
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        self.skill = self.skills[index]["skill"]
        self.unit = self.unit_grade = None
        self.incorrect_only = False
        self.review_due = False
        self.queue, self.current = [], None
        self._refill()
        if not self.queue:
            return Screen(
                "There are no new questions of that type right now.",
                [[("‹ Back", "epc|menu")]],
            )
        return self._question_screen()

    def _progress_screen(self) -> Screen:
        data = self.api.esslce_progress(self.user_id, self.kind, self.subject)
        self._recommendation = data.get("recommendation")
        lines = [f"📊 {pretty_subject(self.subject)} progress"]
        if not data["attempted"]:
            lines.append("\nYou haven't answered any questions in this subject yet.")
            return Screen("\n".join(lines), [[("‹ Back", "epc|menu")]])

        pct = round(100 * data["correct"] / data["attempted"])
        lines.append(f"\nOverall: {data['correct']}/{data['attempted']} correct ({pct}%)")

        weak_units = [u for u in data["units"] if u["attempted"] >= 3][:3]
        if weak_units:
            lines.append("\nWeakest units:")
            for u in weak_units:
                lines.append(
                    f"  {clip(u['unit'], 40)} (Gr.{u['grade']}): "
                    f"{round(100 * u['accuracy'])}% ({u['attempted']} tries)"
                )
        weak_skills = [s for s in data["skills"] if s["attempted"] >= 3][:3]
        if weak_skills:
            lines.append("\nWeakest question types:")
            for s in weak_skills:
                lines.append(
                    f"  {s['skill']}: {round(100 * s['accuracy'])}% ({s['attempted']} tries)"
                )

        rows = []
        rec = self._recommendation
        if rec:
            label = rec["unit"] if rec["kind"] == "unit" else rec["skill"]
            lines.append(f"\n🎯 Recommended focus: {clip(label, 40)} ({round(100 * rec['accuracy'])}%)")
            rows.append([("▶ Practise this now", "er")])
        else:
            lines.append("\nAnswer more questions and we will show which area to practise next.")
        rows.append([("‹ Back", "epc|menu")])
        return Screen("\n".join(lines), rows)

    def on_recommendation(self) -> Screen:
        rec = self._recommendation
        if not rec:
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        self.paper_id = self.paper_title = None
        self.incorrect_only = False
        self.review_due = False
        if rec["kind"] == "unit":
            self.unit, self.unit_grade = rec["unit"], rec["grade"]
            self.skill = None
        else:
            self.skill = rec["skill"]
            self.unit = self.unit_grade = None
        self.queue, self.current = [], None
        self._refill()
        if not self.queue:
            return Screen(
                "There are no new questions in that area right now.",
                [[("‹ Back", "epc|menu")]],
            )
        return self._question_screen()

    def on_paper(self, index: int) -> Screen:
        if not 0 <= index < len(self.papers):
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        self.paper_id = self.papers[index]["id"]
        self.paper_title = self.papers[index]["title"]
        self.unit = self.unit_grade = None
        self.skill = None
        self.incorrect_only = False
        self.review_due = False
        self.queue, self.current = [], None
        self.exam_results = []
        self.answered = self.correct = 0
        res = self.api.esslce_next(self.user_id, self.kind, self.subject, paper_id=self.paper_id)
        self.queue = res["questions"]
        if not self.queue:
            back = "em|exam" if self.mode == "exam" else "epc|menu"
            return Screen("This paper has no questions ready yet.", [[("‹ Back", back)]])
        return self._question_screen()

    # ---- the question loop ----------------------------------------------------------------------------------
    def _refill(self) -> None:
        res = self.api.esslce_next(
            self.user_id,
            self.kind,
            self.subject,
            unit=self.unit,
            grade=self.unit_grade,
            skill=self.skill,
            incorrect_only=self.incorrect_only,
            review_due=self.review_due,
            count=BATCH,
        )
        # never repeat a question inside one session
        self.queue = [q for q in res["questions"] if q["id"] not in self.answered_ids]

    def _header(self, q) -> str:
        """The question's number as printed on its paper, so a student can find it in the paper later."""
        unit = f" · {clip(q.get('unit') or '', 40)}" if q.get("unit") else ""
        return f"Question {q['item_no']} · {pretty_subject(self.subject)}{unit}"

    def _end_button(self) -> tuple:
        return ("■ End exam", "ex") if self.mode in ("exam", "diagnostic") else ("■ End practice", "ex")

    def _question_screen(self) -> Screen:
        self.asking_question_id = None  # a new question means any earlier chat context is no longer relevant
        self.feedback = None
        self.current = self.queue.pop(0)
        return self._render_question(self.current)

    def _render_question(self, q) -> Screen:
        body = "\n".join(f"{L}) {clip(opt, 200)}" for L, opt in zip(LETTERS, q["options"]))
        passage = f"{clip(q['passage_text'], 700)}\n\n" if q.get("passage_text") else ""
        # The printed directions above the item ("presented in the form of conversations ... complete the
        # dialogue") are part of the question: without them a conversation item reads as a bare statement.
        directions = f"📋 {clip(q['section'], 300)}\n\n" if q.get("section") else ""
        # A has_diagram item's stem/options alone are incomplete (they refer to a figure/table the vision
        # model couldn't transcribe as text) - its real source page photo is sent as its own message, same
        # self-contained-caption pattern as _feedback_screen's explanation image (a photo upload can land
        # out of order against a later question's faster text edit); the text edit still carries the full
        # stem/options too, both because they're genuinely readable text (just incomplete, not broken) and
        # so the student sees SOMETHING immediately while the slower photo upload is still in flight.
        # diagram_image_base64 takes priority when a question somehow has both - the real page photo is
        # strictly more informative (it already shows any math on the printed page too).
        diagram_image = q.get("diagram_image_base64")
        stem_image = None if diagram_image else q.get("stem_image_base64")
        if diagram_image:
            text = f"{self._header(q)}\n\n{directions}{passage}{clip(q['stem'], 500)}\n\n{body}"
            image_caption = f"{self._header(q)}\n\n{clip(q['stem'], 300)}\n\n{body}"
        elif stem_image:
            # Unlike the diagram case, the stem/options text here is actually BROKEN (raw, unrendered
            # LaTeX) - showing it even briefly while the photo uploads would show the bug this feature
            # exists to fix, so the text edit stays header-only instead.
            text = f"{self._header(q)}\n\n{directions}".rstrip()
            image_caption = f"{self._header(q)}\n\n{clip(q['stem'], 300)}\n\n{body}"
        else:
            text = f"{self._header(q)}\n\n{directions}{passage}{clip(q['stem'], 500)}\n\n{body}"
            image_caption = None
        image = diagram_image or stem_image
        return Screen(
            text,
            [
                [(L, f"ea|{q['id']}|{i}") for i, L in enumerate(LETTERS)],
                [self._end_button()],
            ],
            image_base64=image,
            image_caption=image_caption,
        )

    def on_answer(self, question_id: int, chosen: int):
        if question_id in self.answered_ids:
            return None  # double tap
        if not self.current or self.current["id"] != question_id or not 0 <= chosen < 4:
            raise FlowError("That question is no longer active. Tap 🎓 Grade 12 exams to continue.")
        q = self.current
        res = self.api.esslce_answer(self.user_id, question_id, chosen, mode=self.mode)
        self.answered_ids.add(question_id)
        self.answered += 1
        self.correct += bool(res["is_correct"])
        self.current = None

        if self.mode in ("exam", "diagnostic"):
            # grading is already computed and durably recorded server-side - just don't show it yet
            self.exam_results.append(
                {"item_no": q["item_no"], "unit": q.get("unit"), "skill": q.get("skill"), **res}
            )
            return self.on_next()

        self.feedback = {"q": q, "chosen": chosen, "res": res, "note": res.get("why_wrong"), "full": False}
        return self._feedback_screen(with_images=True)

    def _feedback_screen(self, with_images: bool = False) -> Screen:
        """The verdict, the correct option(s) and the student's pick, and the start of the explanation. The question
        is not repeated, so the message fits a small screen; "📖 Full explanation" and "Why did X look right?" add to
        the same message. Images are sent only the first time (with_images): they are separate messages that stay
        in the chat when this text is edited."""
        f = self.feedback
        q, chosen, res = f["q"], f["chosen"], f["res"]
        correct = res["correct_indices"]  # empty when no printed option is correct
        if res["is_correct"]:
            verdict = "✅ Correct!"
        elif correct:
            letters = " and ".join(LETTERS[i] for i in correct)
            verdict = f"❌ Not quite. The correct answer is {letters}."
        else:
            verdict = "❌ Not quite."
        if res.get("answer_note"):  # a faulty printed question: say what is wrong with its options
            verdict += f"\n\n⚠️ {res['answer_note']}"
        # A math-bearing stem/options is shown via stem_image_base64 (set on the question payload
        # /next already returned, same field _question_screen uses) rather than repeated here as
        # broken raw LaTeX text - the correct LETTER is still always stated in `verdict` above even
        # when the actual option text isn't repeated, so "which one was right" is never lost.
        stem_image = q.get("stem_image_base64")
        if stem_image:
            stem_block = ""
        else:
            lines = [
                f"{L}) {clip(opt, 200)}" + ("  ✅" if i in correct else "  ❌ (your answer)")
                for i, (L, opt) in enumerate(zip(LETTERS, q["options"]))
                if i in correct or i == chosen
            ]
            stem_block = "\n".join(lines)
        text = f"{verdict}\n\n{stem_block}".rstrip()
        explanation_image = res.get("explanation_image_base64")
        explanation = res.get("explanation") or ""
        limit = 1200 if f["full"] else SHORT_EXPLANATION
        long = False
        if not explanation_image and explanation:
            long = len(" ".join(explanation.split())) > SHORT_EXPLANATION
            text += f"\n\nWhy: {clip(explanation, limit)}"
        elif res.get("supporting_quote"):
            text += f"\n\nWhy: {clip(explanation, 400)}\nTextbook: “{clip(res['supporting_quote'], 200)}”"
        # When there's an image, it's sent as ITS OWN message (Telegram can't attach a photo to an
        # edited text message) - a slow photo upload can finish later than a fast text edit for a
        # following question, so the caption repeats verdict+options here. That way each message is
        # self-contained and still makes sense on its own however the two end up ordered in the chat,
        # instead of relying on the image staying next to a separate text message that explains it.
        # explanation_image stays the PRIMARY image (unchanged from before) when both it and a math-
        # bearing stem_image exist for the same question - stem_image becomes the second, "extra"
        # photo in that case, rather than trying to merge two unrelated images into one.
        image = explanation_image or stem_image
        image_caption = None
        if explanation_image:
            if stem_image:
                image_caption = f"{verdict}\n\nSee the question photo below for the options."
            else:
                short_lines = [
                    f"{L}) {clip(opt, 100)}" + ("  ✅" if i in correct else "")
                    for i, (L, opt) in enumerate(zip(LETTERS, q["options"]))
                ]
                image_caption = f"{verdict}\n\n{clip(q['stem'], 300)}\n\n" + "\n".join(short_lines)
        elif stem_image:
            image_caption = verdict
        extra_image = stem_image if (explanation_image and stem_image) else None
        extra_image_caption = "The question" if extra_image else None
        buttons = []
        if long and not f["full"]:
            buttons.append([("📖 Full explanation", f"ef|{q['id']}")])
        if not res["is_correct"]:
            if f["note"]:
                text += why_wrong_text(f["note"])
            else:
                buttons.append(why_wrong_button("ew", q["id"], chosen))
        buttons += [
            [("🔍 Explain more", f"ee|{q['id']}")],
            [("💬 Ask about this", f"eq|{q['id']}")],
            [("Next question ➡", "en")],
            [self._end_button()],
        ]
        if not with_images:
            return Screen(text, buttons)
        return Screen(
            text,
            buttons,
            image_base64=image,
            image_caption=image_caption,
            extra_image_base64=extra_image,
            extra_image_caption=extra_image_caption,
        )

    def _feedback_on_screen(self, question_id: int) -> dict:
        if not self.feedback or self.feedback["q"]["id"] != question_id:
            raise FlowError("That answer is no longer on screen. Tap 🎓 Grade 12 exams to continue.")
        return self.feedback

    def on_full_explanation(self, question_id: int) -> Screen:
        self._feedback_on_screen(question_id)["full"] = True
        return self._feedback_screen()

    @staticmethod
    def _citation_line(citation: dict | None) -> str:
        """Built entirely from fields the backend resolved from the Chunk/Textbook rows - never from the
        LLM's own words, so a page number here is never something the model could have invented."""
        if not citation:
            return ""
        parts = [
            citation["textbook"],
            f"Grade {citation['grade']}",
            citation.get("unit_or_chapter"),
            citation.get("section"),
        ]
        if citation.get("page_start"):
            page = f"p.{citation['page_start']}"
            if citation.get("page_end") and citation["page_end"] != citation["page_start"]:
                page += f"-{citation['page_end']}"
            parts.append(page)
        return "\U0001f4d6 " + ", ".join(p for p in parts if p)

    def on_elaborate(self, question_id: int) -> Screen:
        """"I still don't get it" - a deeper, on-demand explanation (cached server-side per question, so
        this can be slow the first time anyone asks and instant for everyone after)."""
        res = self.api.esslce_elaborate(self.user_id, question_id)
        image = res.get("content_image_base64")
        citation_line = self._citation_line(res.get("citation"))
        if image:
            text = "🔍 Here's a similar worked example:"
        else:
            text = f"🔍 More detail:\n\n{clip(res['content'], 1500)}"
            if citation_line:
                text += f"\n\n{citation_line}"
        return Screen(
            text,
            [
                [("💬 Ask about this", f"eq|{question_id}")],
                [("Next question ➡", "en")],
                [self._end_button()],
            ],
            image_base64=image,
            image_caption="🔍 Worked example" if image else None,
        )

    def on_why_wrong(self, question_id: int, chosen: int) -> Screen:
        """The feedback text with the note added, so nothing already shown is lost. Text only: the
        explanation and question photos were already sent as their own messages and stay in the chat."""
        f = self._feedback_on_screen(question_id)
        if f["chosen"] != chosen or f["note"] or f["res"]["is_correct"]:
            raise FlowError("That answer is no longer on screen. Tap 🎓 Grade 12 exams to continue.")
        f["note"] = self.api.esslce_why_wrong(self.user_id, question_id, chosen)
        return self._feedback_screen()

    def on_ask_start(self, question_id: int) -> Screen:
        self.asking_question_id = question_id
        self.chat_history = []
        return Screen(
            "💬 Type your question about this exam question and send it.",
            [[("Next question ➡", "en")], [self._end_button()]],
        )

    def on_chat_message(self, text: str) -> Screen:
        """Called by the bot's free-text message handler, only while self.asking_question_id is set -
        NEVER cached (unlike on_elaborate), so every message here is a fresh, uncached LLM call."""
        res = self.api.esslce_ask(self.user_id, self.asking_question_id, text, self.chat_history)
        reply = res["reply"]
        self.chat_history.append({"role": "user", "content": text})
        self.chat_history.append({"role": "assistant", "content": reply})
        self.chat_history = self.chat_history[-12:]  # cap what's resent next turn - cost control
        return Screen(
            f"\U0001f4ac {clip(reply, 1500)}",
            [[("Next question ➡", "en")], [self._end_button()]],
        )

    def on_next(self) -> Screen:
        if not self.queue:
            if self.mode == "exam":
                return self._exam_summary_screen()
            if self.mode == "diagnostic":
                # a fixed, one-shot set fetched all at once - never refill from the mixed pool
                return self._diagnostic_summary_screen()
            if self.paper_id is not None:
                # a specific year was chosen (not the mixed pool) - on_paper already fetched every
                # eligible item of that one paper at once, so an empty queue means that whole paper is
                # done, not "try refilling from somewhere else"
                return Screen(
                    f"\U0001f389 You've finished every question in {self.paper_title}.\n\n"
                    + self._summary(),
                    self._finished_rows(),
                )
            self._refill()
        if not self.queue:
            return Screen(
                "\U0001f389 You've answered every available question here.\n\n" + self._summary(),
                self._finished_rows(),
            )
        return self._question_screen()

    def _finished_rows(self) -> list:
        return [
            [("❌ Practise my wrong answers", "erv")],
            [("📊 My progress", "epc|progress")],
            [("‹ Choose another subject", "em|practice")],
        ]

    def _summary(self) -> str:
        if not self.answered:
            return "You haven't answered any questions yet."
        return f"This session: {self.answered} answered, {self.correct} correct ({round(100 * self.correct / self.answered)}%)."

    def _exam_summary_screen(self) -> Screen:
        """The score and the numbers of the wrong questions on one line, with a button to practise them."""
        res = self.api.esslce_exam_summary(self.user_id, self.paper_id)
        pct = round(100 * res["correct"] / res["total_eligible"]) if res["total_eligible"] else 0
        wrong = [str(r["item_no"]) for r in res["results"] if not r["is_correct"]]
        lines = [f"\U0001f4cb Exam finished: {res['correct']} of {res['total_eligible']} correct ({pct}%)"]
        unanswered = res["total_eligible"] - len(res["results"])
        if unanswered > 0:
            lines.append(f"Not answered: {unanswered} (counted as wrong)")
        if wrong:
            lines += ["", "Wrong: " + ", ".join(wrong)]
        return Screen("\n".join(lines), self._summary_rows(bool(wrong)) + [[("‹ Choose another subject", "em|exam")]])

    @staticmethod
    def _summary_rows(any_wrong: bool) -> list:
        return [[("📖 Review my wrong answers", "erv")]] if any_wrong else []

    def _diagnostic_summary_screen(self) -> Screen:
        """Deliberately does NOT claim a 'weakest unit/skill' the way _progress_screen's recommendation
        does - a diagnostic spreads thin across many topics (often just 1 item per unit/skill), and
        recommend_focus's own MIN_ATTEMPTS_FOR_SIGNAL exists precisely because one question is never
        enough to call a topic weak. Shows the honest per-item breakdown instead, and lets the student
        choose where to practice next themselves."""
        total = len(self.exam_results)
        correct = sum(1 for r in self.exam_results if r["is_correct"])
        pct = round(100 * correct / total) if total else 0
        lines = [
            f"\U0001f4cb Quick check finished: {correct} of {total} correct ({pct}%)",
            "",
            f"These {total} questions come from many different topics. This is a first look, not your expected "
            "exam score.",
        ]
        wrong = [r for r in self.exam_results if not r["is_correct"]]
        if wrong:
            lines += ["", "Wrong:"]
            for r in wrong:
                topic = r.get("unit") or r.get("skill") or ""
                topic_part = f" · {clip(topic, 30)}" if topic else ""
                lines.append(f"❌ Question {r['item_no']}{topic_part}")
        return Screen(
            "\n".join(lines),
            self._summary_rows(bool(wrong))
            + [[("▶ Start practising", "em|practice")], [("‹ Choose another subject", "em|diagnostic")]],
        )

    def on_stop(self, confirmed: bool = False) -> Screen:
        """In a full exam or quick check, End asks first: one mistaken tap would otherwise end the exam."""
        if self.mode in ("exam", "diagnostic") and self.current is not None and not confirmed:
            total = self.answered + len(self.queue) + 1
            return Screen(
                f"End the exam now? You answered {self.answered} of {total}.",
                [[("▶ Continue exam", "exc")], [("■ End and see my score", "exy")]],
            )
        self.queue, self.current, self.feedback = [], None, None
        if self.mode == "exam" and self.exam_results:
            return self._exam_summary_screen()
        if self.mode == "diagnostic" and self.exam_results:
            return self._diagnostic_summary_screen()
        rows = [[("▶ Practise again", "eag")], [("📊 My progress", "epc|progress")]] if self.subject else []
        return Screen("■ Practice finished.\n\n" + self._summary(), rows)

    def on_continue_exam(self) -> Screen:
        if self.current is None:
            raise FlowError("This exam has ended. Tap 🎓 Grade 12 exams to start again.")
        return self._render_question(self.current)

    def on_again(self) -> Screen:
        """The same subject and choice again; questions already answered in this session are skipped. A chosen
        year was fetched whole, so it opens the subject's menu instead."""
        if self.subject is None or self.paper_id is not None:
            return self._practice_menu() if self.subject else self.start()
        self.mode = "practice"
        self.queue, self.current = [], None
        self._refill()
        if not self.queue:
            return Screen("\U0001f389 You've answered every available question here.", self._finished_rows())
        return self._question_screen()

    def on_review_wrong(self) -> Screen:
        """Practice, one question at a time, on the questions of this subject the student got wrong."""
        if self.subject is None:
            raise FlowError("This menu has expired. Tap 🎓 Grade 12 exams to start again.")
        self.mode = "practice"
        return self.on_practice_choice("incorrect")

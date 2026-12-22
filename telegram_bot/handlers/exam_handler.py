"""
/exam <grade> <subject> <question...>  — text questions, all in one line
Or send a photo of the question with caption "/exam <grade> <subject>"
Or just /exam with nothing after it — a button picks the grade, then the subject, then
either type the question or send a photo (no caption needed at that point: the grade and
subject are already known from the buttons).

All paths hit the same /v1/exam/solve endpoint, which first looks the question up in the past ESSLCE
papers, then among questions other students already asked, so either comes back instantly regardless
of which way this one was submitted.
"""

import asyncio
import base64
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from telegram_bot import api_client
from telegram_bot.api_client import BackendError
from telegram_bot.keyboards import LOGIN_FIRST, premium_markup, profile_grade
from telegram_bot.esslce_flow import EsslceSession
from telegram_bot.handlers.esslce_handler import SESSION_KEY
from telegram_bot.handlers.explain_handler import UNEXPECTED_ERROR, format_answer, friendly_error
from telegram_bot.photos import mark_photo_used

logger = logging.getLogger(__name__)

FLOW_KEY = "exam_flow"  # context.user_data entry while a grade/subject has been picked
# by button but the question itself (typed or photographed) hasn't arrived yet.
USAGE = (
    "Usage: /exam <grade> <subject> <question>\n"
    "Or send a photo of the question with caption: /exam <grade> <subject>"
)
INTRO = "Send a photo or the text of an exam question and I will solve it step by step."


def _grade_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(f"Grade {g}", callback_data=f"xg|{g}") for g in (9, 10, 11, 12)]])


async def _subject_screen(telegram_user_id: int, grade: int) -> tuple[str, InlineKeyboardMarkup | None]:
    """The subjects of one grade, with a last row to pick another grade."""
    subjects = [
        s["subject"]
        for s in (await asyncio.to_thread(api_client.practice_subjects, telegram_user_id, grade))["subjects"]
    ]
    change = [InlineKeyboardButton("‹ Change grade", callback_data="xg|change")]
    if not subjects:
        return f"No subjects available for Grade {grade} yet. Please try another grade.", InlineKeyboardMarkup([change])
    rows = [[InlineKeyboardButton(s.replace("_", " ").title(), callback_data=f"xs|{s}")] for s in subjects]
    return f"{INTRO}\n\nGrade {grade}: which subject?", InlineKeyboardMarkup(rows + [change])


async def start_flow(update: Update, context: ContextTypes.DEFAULT_TYPE, photo_file_id: str | None = None) -> None:
    """The guided flow: the subject list of the student's own grade (or the grade buttons when the account has
    none). A photo already sent (photos.py) is kept and solved as soon as the subject is picked."""
    uid = update.effective_user.id
    context.user_data[FLOW_KEY] = {"photo_file_id": photo_file_id} if photo_file_id else {}
    grade = await profile_grade(uid)
    if grade is None:
        await update.effective_message.reply_text(f"{INTRO}\n\nWhich grade is this question from?", reply_markup=_grade_keyboard())
        return
    context.user_data[FLOW_KEY]["grade"] = grade
    text, markup = await _subject_screen(uid, grade)
    await update.effective_message.reply_text(text, reply_markup=markup)


async def exam_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Plain text /exam command (no photo). effective_message, not message: also called from
    bot.py's menu_callback when the main menu's Explain-an-exam-question button is tapped, which
    carries no args either - same as typing bare /exam, that starts the grade-button flow below."""
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return

    args = context.args or []
    if not args:
        await start_flow(update, context)
        return
    if len(args) < 3:
        await update.effective_message.reply_text(USAGE)
        return

    try:
        grade = int(args[0])
    except ValueError:
        await update.effective_message.reply_text(
            "Grade must be a number between 9 and 12.\n\n" + USAGE
        )
        return

    subject = args[1]
    question = " ".join(args[2:])
    await _solve_and_reply(
        update, context, telegram_user_id, grade, subject, question_text=question
    )


async def exam_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Grade and subject buttons from the guided /exam flow above (callback_data xg|<grade>,
    xs|<subject>) - mirrors practice_handler.py's pg|/ps| pattern, reusing api_client.practice_subjects
    for the subject list since it's the same per-grade textbook-subject pool /explain and /exam
    both validate against."""
    query = update.callback_query
    await query.answer()
    telegram_user_id = query.from_user.id
    kind, value = query.data.split("|", 1)

    flow = context.user_data.get(FLOW_KEY)
    if flow is None:
        await query.edit_message_text("This menu expired. Tap 📷 Solve a question to start again.")
        return
    if kind == "xg":
        if value == "change":
            await query.edit_message_text("Which grade is this question from?", reply_markup=_grade_keyboard())
            return
        flow["grade"] = int(value)
        text, markup = await _subject_screen(telegram_user_id, flow["grade"])
        await query.edit_message_text(text, reply_markup=markup)
        return

    # kind == "xs"
    if "grade" not in flow:
        await query.edit_message_text("This menu expired. Tap 📷 Solve a question to start again.")
        return
    flow["subject"] = value
    subject_name = value.replace('_', ' ').title()
    if flow.get("photo_file_id"):  # the photo came first (photos.py): solve it now
        context.user_data.pop(FLOW_KEY, None)
        await query.edit_message_text(f"Grade {flow['grade']}, {subject_name}.")
        file = await context.bot.get_file(flow["photo_file_id"])
        image_base64 = base64.b64encode(bytes(await file.download_as_bytearray())).decode()
        await _solve_and_reply(update, context, telegram_user_id, flow["grade"], value, image_base64=image_base64)
        return
    await query.edit_message_text(
        f"Grade {flow['grade']}, {subject_name}: now type your question, or send a photo of it."
    )


async def exam_photo_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """A photo sent with caption "/exam <grade> <subject>", OR a bare photo (any caption, or none)
    while a grade+subject is already pending from the guided button flow above. Silently does
    nothing on any other caption (e.g. "/submit_receipt ...") with no pending flow, so it never
    interferes with payment_handler's own receipt_photo_handler registered on the same update."""
    caption = update.message.caption or ""
    telegram_user_id = update.effective_user.id
    flow = context.user_data.get(FLOW_KEY)

    if caption.startswith("/exam") or (flow and flow.get("grade") is not None and flow.get("subject")):
        mark_photo_used(update, context)
    if caption.startswith("/exam"):
        if not api_client.is_logged_in(telegram_user_id):
            await update.message.reply_text(LOGIN_FIRST)
            return
        caption_args = caption.replace("/exam", "").split()
        if len(caption_args) < 2:
            await update.message.reply_text(
                "Send the photo with a caption like: /exam 12 Physics"
            )
            return
        try:
            grade = int(caption_args[0])
        except ValueError:
            await update.message.reply_text("Grade must be a number between 9 and 12.")
            return
        subject = caption_args[1]
    elif flow and flow.get("grade") is not None and flow.get("subject"):
        grade, subject = flow["grade"], flow["subject"]
        context.user_data.pop(FLOW_KEY, None)  # one-shot: the next photo needs a fresh /exam
    else:
        return

    photo = update.message.photo[-1]  # highest resolution variant Telegram sends
    file = await photo.get_file()
    image_bytes = await file.download_as_bytearray()
    image_base64 = base64.b64encode(bytes(image_bytes)).decode()

    await _solve_and_reply(
        update, context, telegram_user_id, grade, subject, image_base64=image_base64
    )


async def exam_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Plain text while a grade+subject is pending from the guided /exam button flow - the
    question itself still has to be typed (it's open-ended), this is just the part after the
    buttons. Silently ignores everything else, same convention as esslce_handler.esslce_text_handler
    registered on the same filter (both check their own state, see bot.py for why they need
    separate handler groups)."""
    flow = context.user_data.get(FLOW_KEY)
    if not flow or flow.get("grade") is None or not flow.get("subject"):
        return
    telegram_user_id = update.effective_user.id
    grade, subject = flow["grade"], flow["subject"]
    context.user_data.pop(FLOW_KEY, None)  # one-shot: the next message needs a fresh /exam
    await _solve_and_reply(update, context, telegram_user_id, grade, subject, question_text=update.message.text)


async def _solve_and_reply(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    telegram_user_id: int,
    grade: int,
    subject: str,
    question_text: str | None = None,
    image_base64: str | None = None,
) -> None:
    await update.effective_message.reply_text(
        "Checking if this question's been answered before..."
    )
    try:
        result = await asyncio.to_thread(
            api_client.exam_solve,
            telegram_user_id,
            grade,
            subject,
            question_text=question_text,
            image_base64=image_base64,
        )
    except BackendError as e:
        if e.status_code == 402:
            await update.effective_message.reply_text(
                "You have used all your free uses for new exam questions. Get Premium for unlimited use.",
                reply_markup=premium_markup(),
            )
            return
        await update.effective_message.reply_text(friendly_error(e))
        return
    except Exception:
        logger.exception("Unexpected error in /exam solve")
        await update.effective_message.reply_text(UNEXPECTED_ERROR)
        return

    prefix = {
        "cache": "(Asked before, instant)",
        "exam_bank": "(Found in a past ESSLCE exam, instant)",
        "generated": "(Here's how to work it out yourself)",
        "unverified": "(Here's how to work it out. It could not be double-checked, so it didn't use one of your free uses)",
        "no_match": "(Your textbooks don't cover this question, so it didn't use one of your free uses)",
    }.get(result["source"], "(New answer)")
    markup = None
    if result.get("exam_bank_question_id"):
        # A past exam question: the same "explain more" / "ask about this" buttons as /esslce, served by that
        # flow's session (its on_elaborate / on_ask_start read no earlier state, so a fresh session works).
        qid = result["exam_bank_question_id"]
        context.user_data[SESSION_KEY] = EsslceSession(api_client, telegram_user_id)
        markup = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔍 Explain more", callback_data=f"ee|{qid}")],
            [InlineKeyboardButton("💬 Ask about this", callback_data=f"eq|{qid}")],
        ])
    await update.effective_message.reply_text(
        f"{prefix}\n\n" + format_answer(result["answer"], result["citations"]), reply_markup=markup
    )

import asyncio
import base64
import io
import logging

from telegram import InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from telegram_bot import api_client
from telegram_bot.api_client import BackendError
from telegram_bot.keyboards import LOGIN_FIRST, inline_keyboard, premium_markup
from telegram_bot.esslce_flow import EsslceSession
from telegram_bot.practice_flow import FlowError

logger = logging.getLogger(__name__)

SESSION_KEY = "esslce_session"
# Shown whenever something NEITHER FlowError NOR BackendError catches goes wrong (an LLM call that
# outlasts even the bumped client timeout, a dropped connection, a malformed response, ...) - the
# one thing every one of these failures must never do is leave "Working it out..."/"Thinking..."
# frozen on screen forever with no way forward except guessing to retype /esslce.
UNEXPECTED_ERROR = "That took too long or something went wrong. Tap 🎓 Grade 12 exams to continue."


def keyboard(screen) -> InlineKeyboardMarkup | None:
    return inline_keyboard(screen.buttons)


def friendly_esslce_error(e: BackendError) -> str:
    if e.status_code == 401:
        return "Your session expired. Please tap 🔐 Log in again."
    if e.status_code == 402:
        return "You have used all your free uses. Get Premium for unlimited use for a full year."
    if e.status_code in (400, 404, 409, 422):
        return f"That didn't work: {e.detail}"
    if e.status_code == 503:
        return "The service is busy right now. Please try again in a minute."
    return "Something went wrong on our side. Please try again in a moment."


async def esslce_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # effective_message, not message: also called from bot.py's menu_callback with a
    # CallbackQuery-type Update (no .message of its own) when the main menu's ESSLCE button
    # is tapped.
    user_id = update.effective_user.id
    if not api_client.is_logged_in(user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return
    session = EsslceSession(api_client, user_id)
    context.user_data[SESSION_KEY] = session
    screen = session.start()
    await update.effective_message.reply_text(screen.text, reply_markup=keyboard(screen))


async def _show(query, screen) -> None:
    """Edits the existing message with the screen text (same as the practice flow), then sends the
    rendered LaTeX explanation as a separate photo message when the screen carries one - Telegram can't
    turn an existing text message into a photo message via edit. The photo upload is a slower network
    round trip than the text edit; if the student answers the next question before it finishes, that
    question's (fast, text-only) edit can land before this (slow, image) message in the chat. The photo's
    caption therefore repeats the verdict+options itself (Screen.image_caption) so the message is still
    fully self-contained however the two end up ordered, rather than relying on staying next to the text
    message it answers."""
    try:
        await query.edit_message_text(text=screen.text, reply_markup=keyboard(screen))
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise
    if screen.image_base64:
        photo = io.BytesIO(base64.b64decode(screen.image_base64))
        photo.name = "solution.png"
        await query.message.chat.send_photo(photo, caption=screen.image_caption)
    if screen.extra_image_base64:
        photo = io.BytesIO(base64.b64decode(screen.extra_image_base64))
        photo.name = "question.png"
        await query.message.chat.send_photo(photo, caption=screen.extra_image_caption)


async def esslce_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Free-text messages, routed here ONLY while the student is mid-"Ask about this" conversation
    (session.asking_question_id set by on_ask_start). Any other free text - no active esslce session, or
    one that isn't currently in a chat - is silently ignored here, not treated as an error: this handler
    has no way to know whether some other feature meant to claim that message instead."""
    session = context.user_data.get(SESSION_KEY)
    if (
        session is None
        or session.asking_question_id is None
        or not api_client.is_logged_in(update.effective_user.id)
    ):
        return
    # esslce_ask (api_client.py) is always a fresh LLM call, never cached - the slowest call this
    # handler makes, so it's the one most worth a "something's happening" signal (explain_handler.py
    # and exam_handler.py already do this; this was the one slow-call pair missing it).
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    await update.message.reply_text("Thinking...")
    try:
        screen = await asyncio.to_thread(session.on_chat_message, update.message.text)
    except BackendError as e:
        await update.message.reply_text(friendly_esslce_error(e), reply_markup=premium_markup() if e.status_code == 402 else None)
        return
    except Exception:
        logger.exception("Unexpected error in esslce chat message handling")
        await update.message.reply_text(UNEXPECTED_ERROR)
        return
    await update.message.reply_text(screen.text, reply_markup=keyboard(screen))
    if screen.image_base64:
        photo = io.BytesIO(base64.b64decode(screen.image_base64))
        photo.name = "solution.png"
        await update.message.chat.send_photo(photo, caption=screen.image_caption)
    if screen.extra_image_base64:
        photo = io.BytesIO(base64.b64decode(screen.extra_image_base64))
        photo.name = "question.png"
        await update.message.chat.send_photo(photo, caption=screen.extra_image_caption)


async def esslce_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Every button of the /esslce menu."""
    query = update.callback_query
    session = context.user_data.get(SESSION_KEY)
    if session is None or not api_client.is_logged_in(query.from_user.id):
        await query.answer(
            "This menu has expired. Tap 🎓 Grade 12 exams to start again.", show_alert=True
        )
        return
    if query.data.startswith("ee|"):
        # on_elaborate (esslce_flow.py) is always a fresh LLM call, same as esslce_ask above -
        # same "something's happening" signal, done as an edit of the tapped message itself
        # rather than a new reply (matching how practice_callback/esslce_callback already only
        # ever edit the one message in place, never append a second one for a button tap).
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        try:
            await query.edit_message_text("Working it out...")
        except BadRequest:
            pass
    elif query.data.startswith("ew|"):
        # the first request for a question is one LLM call; the feedback stays on screen meanwhile
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    try:
        screen = await asyncio.to_thread(session.handle, query.data)
    except FlowError as e:
        await query.answer(str(e), show_alert=True)
        return
    except BackendError as e:
        await query.answer(friendly_esslce_error(e), show_alert=True)
        if e.status_code == 402:  # a pop-up cannot hold a button, so the way to Premium comes as a message
            await query.message.reply_text(friendly_esslce_error(e), reply_markup=premium_markup())
        return
    except Exception:
        logger.exception("Unexpected error handling esslce callback %s", query.data)
        await query.answer(UNEXPECTED_ERROR, show_alert=True)
        try:
            await query.edit_message_text(UNEXPECTED_ERROR)
        except BadRequest:
            pass
        return
    await query.answer()
    if screen is None:  # e.g. the student tapped the same answer twice
        return
    try:
        await _show(query, screen)
    except Exception:
        logger.exception("Unexpected error showing esslce screen for %s", query.data)
        try:
            await query.edit_message_text(UNEXPECTED_ERROR)
        except BadRequest:
            pass


async def send_screen(bot, chat_id: int, screen) -> None:
    """A Screen as NEW messages (text, then any images) - for flows that start from a button on a
    message that must stay as it is, unlike _show() which edits the tapped message in place."""
    await bot.send_message(chat_id, screen.text, reply_markup=keyboard(screen))
    for image, caption, name in (
        (screen.image_base64, screen.image_caption, "solution.png"),
        (screen.extra_image_base64, screen.extra_image_caption, "question.png"),
    ):
        if image:
            photo = io.BytesIO(base64.b64decode(image))
            photo.name = name
            await bot.send_photo(chat_id, photo, caption=caption)


async def weekly_practice_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """wp|<subject>|<unit_index> - the weekly report's "Practise this unit" button. Opens practice on that unit
    in the ESSLCE (national) section, whose unit list the report's unit_index points into, through the same
    EsslceSession steps the /esslce unit picker uses."""
    query = update.callback_query
    user_id = query.from_user.id
    if not api_client.is_logged_in(user_id):
        await query.answer("Please log in first (tap 🔐 Log in in my private chat), then tap this again.", show_alert=True)
        return
    _, subject, index = query.data.split("|")
    session = EsslceSession(api_client, user_id)
    session.kind, session.mode, session.subject = "national", "practice", subject
    context.user_data[SESSION_KEY] = session
    try:
        session.units = (await asyncio.to_thread(api_client.esslce_units, user_id, "national", subject))["units"]
        screen = await asyncio.to_thread(session.on_unit, int(index))
    except FlowError:
        await query.answer("That unit isn't available any more. Tap 🎓 Grade 12 exams to pick another.", show_alert=True)
        return
    except BackendError as e:
        await query.answer(friendly_esslce_error(e), show_alert=True)
        return
    await query.answer()
    await send_screen(context.bot, user_id, screen)

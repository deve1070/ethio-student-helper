"""The bot's button interface: a keyboard that stays at the bottom of a private chat, so students and admins
never have to type a command.

  Reply keyboard (always visible)   tapping a button sends its label as a plain text message;
                                    menu_text_handler (registered before every other text handler) maps
                                    the label back to an action and stops the text reaching the others.
  Account / Admin                   open an inline sub-menu (callback_data m|<action>), handled by
                                    menu_callback.
  Guided input                      actions that need a value (grant access, add a school, make an
                                    ambassador, send a receipt, a reminder time) ask for it in the chat; the next text
                                    message is read by awaiting_text_handler (AWAIT_KEY in user_data).

Students and admins see different keyboards: an admin's has an extra Admin row. Whether a user is an admin
comes from the backend's /v1/auth/me (is_admin) and is kept in context.user_data; showing the row grants
nothing, since every admin route checks the flag again. Typed commands still work, but nothing tells
students to type them.
"""
import asyncio
import logging

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import ApplicationHandlerStop, ContextTypes

from telegram_bot import api_client, channel_posts, mass_challenge
from telegram_bot import store as bot_store
from telegram_bot.api_client import BackendError
from telegram_bot.config import TELEGRAM_CHANNEL_URL
from telegram_bot.handlers import exam_handler, explain_handler
from telegram_bot.handlers.auth_handler import LOGIN_FLOW_KEY, login_command, logout_command
from telegram_bot.handlers.esslce_handler import SESSION_KEY as ESSLCE_SESSION_KEY
from telegram_bot.handlers.esslce_handler import esslce_command
from telegram_bot.handlers.exam_handler import exam_command
from telegram_bot.handlers.explain_handler import explain_command
from telegram_bot.handlers.payment_handler import (
    LOGIN_FIRST,
    RECEIPT_KEY,
    grant_access,
    parse_identifiers,
    pending_payments_command,
    pending_payouts_command,
    status_command,
    subscribe_command,
)
from telegram_bot.handlers.practice_handler import practice_command, progress_command
from telegram_bot.handlers.reminder_handler import remind_command
from telegram_bot.handlers.schools_handler import add_school, make_ambassador, schools_command
from telegram_bot.i18n import AM, tr

logger = logging.getLogger(__name__)

ROLE_KEY = "is_admin"  # context.user_data: the backend's is_admin, read at /start, login and first message
KEYBOARD_SENT_KEY = "keyboard_sent"  # context.user_data: this process already sent this user a keyboard
AWAIT_KEY = "awaiting"  # context.user_data: {"kind": ...} while a guided action waits for typed input

# Only "start" is listed in Telegram's "/" menu; everything else is a button.
COMMANDS = [BotCommand("start", "Show the menu")]

LOGGED_OUT_ROWS = [
    [("🔐 Login", "login")],
    [("🆘 Help", "help"), ("🌐 Language", "language")],
]
STUDENT_ROWS = [
    [("📝 Practice", "practice"), ("🎓 ESSLCE past papers", "esslce")],
    [("❓ Ask the textbook", "explain"), ("📷 Exam question", "exam")],
    [("📊 Progress", "progress"), ("⏰ Reminders", "remind")],
    [("👤 Account", "account"), ("🆘 Help", "help")],
]
ADMIN_ROW = [("🛠 Admin", "admin")]

ACCOUNT_ROWS = [
    [("💳 My status", "status"), ("🛒 Subscribe", "subscribe")],
    [("📤 Send payment receipt", "receipt")],
    [("🌙 Today's group practice", "catchup")],
    [("🌐 Language", "language"), ("🚪 Logout", "logout")],
]
ADMIN_ROWS = [
    [("💰 Pending payments", "a_payments"), ("💸 Pending payouts", "a_payouts")],
    [("🎁 Grant free access", "a_grant")],
    [("🏫 Schools", "a_schools"), ("➕ Add school", "a_add_school")],
    [("🎖 Make ambassador", "a_ambassador")],
    [("📣 Channel stats", "a_channel")],
]
GRANT_DAYS = (30, 90, 180, 365)


def _label_actions() -> dict:
    """Every reply-keyboard label, in English and Amharic, mapped to its action."""
    out = {}
    for rows in (LOGGED_OUT_ROWS, STUDENT_ROWS, [ADMIN_ROW]):
        for row in rows:
            for label, action in row:
                out[label] = action
                out[AM.get(label, label)] = action
    return out


LABEL_ACTIONS = _label_actions()


def keyboard_for(uid: int, logged_in: bool, is_admin: bool) -> ReplyKeyboardMarkup:
    rows = STUDENT_ROWS + ([ADMIN_ROW] if is_admin else []) if logged_in else LOGGED_OUT_ROWS
    return ReplyKeyboardMarkup(
        [[KeyboardButton(tr(uid, label)) for label, _ in row] for row in rows],
        resize_keyboard=True,
        is_persistent=True,
    )


def _inline(uid: int, rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(tr(uid, label), callback_data=f"m|{action}") for label, action in row] for row in rows]
    )


async def refresh_role(uid: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Reads is_admin from the backend for a logged-in user; False when logged out or unreachable."""
    is_admin = False
    if api_client.is_logged_in(uid):
        try:
            is_admin = bool((await asyncio.to_thread(api_client.profile, uid)).get("is_admin"))
        except BackendError:
            is_admin = bool(context.user_data.get(ROLE_KEY))  # keep what we knew
    context.user_data[ROLE_KEY] = is_admin
    return is_admin


async def send_keyboard(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    """Sends `text` with the keyboard this user should see now. Private chats only: in a group the
    keyboard would cover every member's input."""
    if update.effective_chat is None or update.effective_chat.type != "private":
        await update.effective_message.reply_text(text)
        return
    uid = update.effective_user.id
    is_admin = await refresh_role(uid, context)
    context.user_data[KEYBOARD_SENT_KEY] = True
    await update.effective_chat.send_message(
        text, reply_markup=keyboard_for(uid, api_client.is_logged_in(uid), is_admin)
    )


def cancel_pending_input(context: ContextTypes.DEFAULT_TYPE) -> None:
    """A button tap ends whatever typed input the bot was waiting for, so the next message is not
    mistaken for a password, a question or an admin value."""
    for key in (LOGIN_FLOW_KEY, exam_handler.FLOW_KEY, explain_handler.FLOW_KEY, AWAIT_KEY, RECEIPT_KEY):
        context.user_data.pop(key, None)
    session = context.user_data.get(ESSLCE_SESSION_KEY)
    if session is not None and getattr(session, "asking_question_id", None) is not None:
        session.asking_question_id = None


# ---------------------------------------------------------------------------- start, help, language
WELCOME = (
    "Welcome to the Ethiopian Student Helper! Everything is on the buttons at the bottom of the chat.\n\n"
    "Tip: tap 🔐 Login once even if you already use the app. It links this chat to your account, which "
    "is also what lets you reset your password from the app if you ever forget it."
)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cancel_pending_input(context)
    await send_keyboard(update, context, tr(update.effective_user.id, WELCOME))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """The channel link is the same setting the app's Profile page shows (TELEGRAM_CHANNEL_URL)."""
    uid = update.effective_user.id
    parts = [tr(uid, "Use the buttons at the bottom of the chat. Not logged in yet? Tap 🔐 Login. "
                     "Have a question about your textbook? Tap ❓ Ask the textbook.")]
    if TELEGRAM_CHANNEL_URL:
        parts.append(tr(uid, "Follow our channel for updates and study tips:\n{url}", url=TELEGRAM_CHANNEL_URL))
    parts.append(tr(uid, "Developed by Dawit and Betsinat."))
    await update.effective_message.reply_text("\n\n".join(parts))


async def language_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("English", callback_data="lang|en"), InlineKeyboardButton("አማርኛ", callback_data="lang|am")]]
    )
    await update.effective_message.reply_text(tr(update.effective_user.id, "Choose your language:"), reply_markup=keyboard)


async def language_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    lang = query.data.split("|", 1)[1]
    uid = query.from_user.id
    bot_store.get_store().set_lang(uid, lang)
    await query.answer()
    await query.edit_message_reply_markup(reply_markup=None)
    # the keyboard's labels are in the chosen language, so it is sent again
    await send_keyboard(update, context, tr(uid, "Language set to Amharic." if lang == "am" else "Language set to English."))


# ---------------------------------------------------------------------------- sub-menus
async def account_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    await update.effective_message.reply_text(tr(uid, "Your account:"), reply_markup=_inline(uid, ACCOUNT_ROWS))


async def admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    if not await refresh_role(uid, context):
        await update.effective_message.reply_text("This menu is for admins only.")
        return
    await update.effective_message.reply_text("Admin tools:", reply_markup=_inline(uid, ADMIN_ROWS))


async def _ask(update: Update, context: ContextTypes.DEFAULT_TYPE, kind: str, prompt: str, **extra) -> None:
    context.user_data[AWAIT_KEY] = {"kind": kind, **extra}
    await update.effective_message.reply_text(prompt)


async def _require_login(update: Update) -> bool:
    if api_client.is_logged_in(update.effective_user.id):
        return True
    await update.effective_message.reply_text(LOGIN_FIRST)
    return False


async def receipt_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _require_login(update):
        return
    await _ask(update, context, "receipt_txid",
               "Type the transaction id from your Telebirr or CBE receipt (you'll send the photo next).")


async def grant_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _ask(update, context, "grant_ids",
               "Send the phone number or email of each student to give free access to. For a whole class, "
               "send them all in one message, separated by spaces or new lines.")


async def add_school_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _ask(update, context, "school_name", "Type the school's full name, e.g. Menelik II Secondary School.")


async def ambassador_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _ask(update, context, "ambassador_id", "Send the phone number or email of the student to make an ambassador.")


ACTIONS = {
    # reply keyboard
    "login": login_command,
    "practice": practice_command,
    "esslce": esslce_command,
    "explain": explain_command,
    "exam": exam_command,
    "progress": progress_command,
    "remind": remind_command,
    "account": account_menu,
    "help": help_command,
    "language": language_command,
    "admin": admin_menu,
    # Account sub-menu
    "status": status_command,
    "subscribe": subscribe_command,
    "receipt": receipt_start,
    "catchup": mass_challenge.catchup_command,
    "logout": logout_command,
    # Admin sub-menu (each backend route checks is_admin itself)
    "a_payments": pending_payments_command,
    "a_payouts": pending_payouts_command,
    "a_grant": grant_start,
    "a_schools": schools_command,
    "a_add_school": add_school_start,
    "a_ambassador": ambassador_start,
    "a_channel": channel_posts.channel_stats_command,
}


async def menu_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """A tapped reply-keyboard button (its label arrives as text). Registered in the earliest group, and
    stops the update there, so the label never reaches a handler that is waiting for typed input."""
    action = LABEL_ACTIONS.get((update.effective_message.text or "").strip())
    if action is None:
        return
    cancel_pending_input(context)
    context.args = []  # the same functions back the typed commands, which read their arguments from here
    await ACTIONS[action](update, context)
    raise ApplicationHandlerStop


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Inline buttons m|<action>: the Account and Admin sub-menus (and the main menu that older messages
    in a student's chat still carry)."""
    query = update.callback_query
    await query.answer()
    data = query.data.split("|")
    if data[1] == "grant_days":  # m|grant_days|<days> from the Grant access flow
        pending = context.user_data.pop("grant_ids", None)
        if not pending:
            await query.edit_message_text("That request expired. Open 🛠 Admin → Grant free access again.")
            return
        await query.edit_message_reply_markup(reply_markup=None)
        await grant_access(update, pending, int(data[2]))
        return
    if data[1] == "ambassador_school":  # m|ambassador_school|<school id>
        identifier = context.user_data.pop("ambassador_id", None)
        if not identifier:
            await query.edit_message_text("That request expired. Open 🛠 Admin → Make ambassador again.")
            return
        await query.edit_message_reply_markup(reply_markup=None)
        await make_ambassador(update, identifier, data[2])
        return
    handler = ACTIONS.get(data[1])
    if handler is None:
        return
    cancel_pending_input(context)
    context.args = []
    await handler(update, context)


async def awaiting_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """The typed value a guided action asked for (AWAIT_KEY). Ignores text when nothing is awaited."""
    waiting = context.user_data.pop(AWAIT_KEY, None)
    if not waiting:
        return
    text = (update.effective_message.text or "").strip()
    kind = waiting["kind"]
    if kind == "remind_time":
        context.args = [text]
        await remind_command(update, context)
    elif kind == "receipt_txid":
        context.user_data[RECEIPT_KEY] = {"transaction_id": text}
        await update.effective_message.reply_text("Now send the photo (or screenshot) of the receipt.")
    elif kind == "grant_ids":
        identifiers = parse_identifiers(text)
        if not identifiers:
            await _ask(update, context, "grant_ids", "I couldn't find a phone number or email there. Send them again.")
            return
        context.user_data["grant_ids"] = identifiers
        await update.effective_message.reply_text(
            f"{len(identifiers)} student(s). For how long?",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(f"{d} days", callback_data=f"m|grant_days|{d}") for d in GRANT_DAYS
            ]]),
        )
    elif kind == "school_name":
        await add_school(update, text)
    elif kind == "ambassador_id":
        context.user_data["ambassador_id"] = text
        try:
            schools = (await asyncio.to_thread(api_client.schools_overview, update.effective_user.id))["schools"]
        except BackendError as e:
            context.user_data.pop("ambassador_id", None)
            await update.effective_message.reply_text("This is for admins only." if e.status_code == 403 else f"That didn't work: {e.detail}")
            return
        if not schools:
            context.user_data.pop("ambassador_id", None)
            await update.effective_message.reply_text("There are no schools yet. Add one first: 🛠 Admin → Add school.")
            return
        await update.effective_message.reply_text(
            "Which school?",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton(s["name"], callback_data=f"m|ambassador_school|{s['id']}")] for s in schools[:40]]
            ),
        )
    raise ApplicationHandlerStop


async def first_message_keyboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Students who used the bot before the button menu existed have no keyboard yet: the first private
    message they send after a bot restart gets it, once. Never stops the update."""
    if context.user_data.get(KEYBOARD_SENT_KEY) or update.effective_chat.type != "private":
        return
    if (update.effective_message.text or "").startswith("/start"):
        return  # start_command sends it
    await send_keyboard(update, context, tr(update.effective_user.id, "👇 Everything is on the buttons below now."))

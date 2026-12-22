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
from telegram_bot.api_client import BackendError
from telegram_bot.handlers import exam_handler, explain_handler
from telegram_bot.handlers.account_admin_handler import show_account
from telegram_bot.handlers.auth_handler import LOGIN_FLOW_KEY, link_by_code, login_command, logout_command
from telegram_bot.handlers.esslce_handler import SESSION_KEY as ESSLCE_SESSION_KEY
from telegram_bot.handlers.esslce_handler import esslce_command
from telegram_bot.handlers.exam_handler import exam_command
from telegram_bot.handlers.explain_handler import explain_command
from telegram_bot.handlers.payment_handler import (
    RECEIPT_KEY,
    grant_access,
    parse_identifiers,
    pending_payments_command,
    pending_payouts_command,
    status_command,
    submit_receipt,
    subscribe_command,
)
from telegram_bot.handlers.practice_handler import practice_command, progress_command
from telegram_bot.handlers.reminder_handler import remind_command
from telegram_bot.handlers.schools_handler import add_school, make_ambassador, schools_command
from telegram_bot.keyboards import LOGIN_FIRST, community_rows, inline_keyboard, web_app_url

logger = logging.getLogger(__name__)

ROLE_KEY = "is_admin"  # context.user_data: the backend's is_admin, read at /start, login and first message
KEYBOARD_SENT_KEY = "keyboard_sent"  # context.user_data: this process already sent this user a keyboard
AWAIT_KEY = "awaiting"  # context.user_data: {"kind": ...} while a guided action waits for typed input

# Only "start" is listed in Telegram's "/" menu; everything else is a button.
COMMANDS = [BotCommand("start", "Show the menu")]

LOGGED_OUT_ROWS = [
    [("🔐 Log in", "login"), ("✨ Create account", "signup")],
    [("🆘 Help", "help")],
]
STUDENT_ROWS = [
    [("📝 Practice", "practice"), ("🎓 Grade 12 exams", "esslce")],
    [("❓ Ask about a topic", "explain"), ("📷 Solve a question", "exam")],
    [("📊 Progress", "progress"), ("⏰ Reminders", "remind")],
    [("👤 Account", "account"), ("⭐ Premium", "subscribe"), ("🆘 Help", "help")],
]
ADMIN_ROW = [("🛠 Admin", "admin")]

ACCOUNT_ROWS = [
    [("💳 My plan", "status"), ("⭐ Get Premium", "subscribe")],
    [("📤 Send payment receipt", "receipt")],
    [("🌙 Today's group questions", "catchup")],
    [("🚪 Log out", "logout")],
]
ADMIN_ROWS = [
    [("💰 Pending payments", "a_payments"), ("💸 Pending payouts", "a_payouts")],
    [("🎁 Grant free access", "a_grant")],
    [("🏫 Schools", "a_schools"), ("➕ Add school", "a_add_school")],
    [("🎖 Make ambassador", "a_ambassador")],
    [("📣 Channel stats", "a_channel")],
    [("🗑 Delete account", "a_delete")],
]
GRANT_DAYS = (30, 90, 180, 365)


# Every reply-keyboard label mapped to its action.
LABEL_ACTIONS = {label: action for rows in (LOGGED_OUT_ROWS, STUDENT_ROWS, [ADMIN_ROW]) for row in rows for label, action in row}

# Labels of the keyboard before 2026-12-22. A reply keyboard stays on a student's phone until the bot sends a new
# one, so a tap on an old label still works, and it also sends the new keyboard, which replaces the old one.
# Safe to delete once every active student has been sent the new keyboard.
RETIRED_LABELS = {
    "🔐 Login": "login",
    "🎓 ESSLCE past papers": "esslce",
    "❓ Ask the textbook": "explain",
    "📷 Exam question": "exam",
}


def keyboard_for(logged_in: bool, is_admin: bool) -> ReplyKeyboardMarkup:
    rows = STUDENT_ROWS + ([ADMIN_ROW] if is_admin else []) if logged_in else LOGGED_OUT_ROWS
    return ReplyKeyboardMarkup(
        [[KeyboardButton(label) for label, _ in row] for row in rows],
        resize_keyboard=True,
        is_persistent=True,
    )


def _inline(rows) -> InlineKeyboardMarkup:
    return inline_keyboard([[(label, f"m|{action}") for label, action in row] for row in rows])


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
        text, reply_markup=keyboard_for(api_client.is_logged_in(uid), is_admin)
    )


def cancel_pending_input(context: ContextTypes.DEFAULT_TYPE) -> None:
    """A button tap ends whatever typed input the bot was waiting for, so the next message is not
    mistaken for a password, a question or an admin value."""
    for key in (LOGIN_FLOW_KEY, exam_handler.FLOW_KEY, explain_handler.FLOW_KEY, AWAIT_KEY, RECEIPT_KEY):
        context.user_data.pop(key, None)
    session = context.user_data.get(ESSLCE_SESSION_KEY)
    if session is not None and getattr(session, "asking_question_id", None) is not None:
        session.asking_question_id = None


# ---------------------------------------------------------------------------- start, help
WELCOME = (
    "Welcome to Ethiopian Student Helper. Practise real Grade 12 exam questions and textbook questions "
    "here in Telegram.\n\n"
    "New here? Tap ✨ Create account.\n"
    "Already have an account (in the app or website)? Tap 🔐 Log in. This connects this chat to your account, "
    "so you can also get password reset codes here."
)
WELCOME_BACK = "Welcome back! Everything is on the buttons at the bottom of the chat."


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cancel_pending_input(context)
    arg = (context.args or [""])[0]
    if arg.startswith("link_"):  # the app's Connect Telegram button
        await link_by_code(update, context, arg[len("link_"):])
        return
    logged_in = api_client.is_logged_in(update.effective_user.id)
    await send_keyboard(update, context, WELCOME_BACK if logged_in else WELCOME)
    if not logged_in and community_rows():
        # visitors can see what we post before they sign up
        await update.effective_message.reply_text(
            "See our daily questions and study tips:", reply_markup=inline_keyboard(community_rows())
        )


async def signup_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Accounts are made on the website or in the app; the button opens the website's signup page."""
    await update.effective_message.reply_text(
        "Create your free account on our website. It takes one minute: your email, a password and your grade.\n\n"
        "Then come back here and tap 🔐 Log in.",
        reply_markup=inline_keyboard([[("✨ Create account", f"{web_app_url()}/signup?src=telegram_bot")]]),
    )


HELP = (
    "What each button does:\n"
    "📝 Practice: questions from your textbooks, with the answer and the page to read\n"
    "🎓 Grade 12 exams: real past national exams, model exams and pilot exams\n"
    "❓ Ask about a topic: type any question about your textbook\n"
    "📷 Solve a question: send a photo or the text of an exam question\n"
    "📊 Progress: see your weakest units\n"
    "⏰ Reminders: a daily practice reminder\n"
    "⭐ Premium: unlimited answers and explanations for a year"
)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """One line per button and link buttons, never bare links. The channel link is the same setting the app's
    Profile page shows (TELEGRAM_CHANNEL_URL); the group link comes from the student's profile when they have one."""
    uid = update.effective_user.id
    logged_in = api_client.is_logged_in(uid)
    group_url = None
    if logged_in:
        try:
            group_url = (await asyncio.to_thread(api_client.profile, uid)).get("private_group_url")
        except BackendError:
            pass
    text = HELP if logged_in else "Not logged in yet? Tap 🔐 Log in. New here? Tap ✨ Create account.\n\n" + HELP
    await update.effective_message.reply_text(
        text + "\n\nDeveloped by Dawit and Betsinat.", reply_markup=inline_keyboard(community_rows(group_url))
    )


# ---------------------------------------------------------------------------- sub-menus
async def account_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text("Your account:", reply_markup=_inline(ACCOUNT_ROWS))


async def admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    if not await refresh_role(uid, context):
        await update.effective_message.reply_text("This menu is for admins only.")
        return
    await update.effective_message.reply_text("Admin tools:", reply_markup=_inline(ADMIN_ROWS))


async def _ask(update: Update, context: ContextTypes.DEFAULT_TYPE, kind: str, prompt: str, **extra) -> None:
    context.user_data[AWAIT_KEY] = {"kind": kind, **extra}
    await update.effective_message.reply_text(prompt)


async def _require_login(update: Update) -> bool:
    if api_client.is_logged_in(update.effective_user.id):
        return True
    await update.effective_message.reply_text(LOGIN_FIRST)
    return False


async def receipt_start(update: Update, context: ContextTypes.DEFAULT_TYPE, photo_file_id: str | None = None) -> None:
    """Asks for the transaction number. With photo_file_id (a receipt photo the student already sent, photos.py)
    the receipt is submitted as soon as the number is typed; otherwise the photo is asked for next."""
    if not await _require_login(update):
        return
    if photo_file_id:
        await _ask(update, context, "receipt_txid", "Type the transaction number from your Telebirr or CBE message "
                   "(for example FT23...).", photo_file_id=photo_file_id)
        return
    await _ask(update, context, "receipt_txid",
               "Type the transaction number from your Telebirr or CBE message (for example FT23...). "
               "You will send the screenshot next.")


async def grant_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _ask(update, context, "grant_ids",
               "Send the email of each student to give free access to. For a whole class, "
               "send them all in one message, separated by spaces or new lines.")


async def add_school_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _ask(update, context, "school_name", "Type the school's full name, e.g. Menelik II Secondary School.")


async def ambassador_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _ask(update, context, "ambassador_id", "Send the email of the student to make an ambassador.")


async def delete_account_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _ask(update, context, "delete_email", "Type the email of the student whose account you want to delete. "
               "I'll show you the account before anything is deleted.")


ACTIONS = {
    # reply keyboard
    "login": login_command,
    "signup": signup_command,
    "practice": practice_command,
    "esslce": esslce_command,
    "explain": explain_command,
    "exam": exam_command,
    "progress": progress_command,
    "remind": remind_command,
    "account": account_menu,
    "help": help_command,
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
    "a_delete": delete_account_start,
}


async def menu_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """A tapped reply-keyboard button (its label arrives as text). Registered in the earliest group, and
    stops the update there, so the label never reaches a handler that is waiting for typed input."""
    label = (update.effective_message.text or "").strip()
    action = LABEL_ACTIONS.get(label) or RETIRED_LABELS.get(label)
    if action is None:
        return
    cancel_pending_input(context)
    if label in RETIRED_LABELS:
        await send_keyboard(update, context, "👇 Your buttons have new names. Here they are.")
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
    elif kind == "receipt_txid" and waiting.get("photo_file_id"):
        file = await context.bot.get_file(waiting["photo_file_id"])
        await submit_receipt(update, text, bytes(await file.download_as_bytearray()))
    elif kind == "receipt_txid":
        context.user_data[RECEIPT_KEY] = {"transaction_id": text}
        await update.effective_message.reply_text("Now send the screenshot (or a photo) of the payment message.")
    elif kind == "grant_ids":
        identifiers = parse_identifiers(text)
        if not identifiers:
            await _ask(update, context, "grant_ids", "I couldn't find an email there. Send them again.")
            return
        context.user_data["grant_ids"] = identifiers
        await update.effective_message.reply_text(
            f"{len(identifiers)} student(s). For how long?",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(f"{d} days", callback_data=f"m|grant_days|{d}") for d in GRANT_DAYS
            ]]),
        )
    elif kind == "delete_email":
        await show_account(update, context, text)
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
    await send_keyboard(update, context, "👇 Everything is on the buttons below now.")

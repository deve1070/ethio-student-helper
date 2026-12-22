import asyncio
from telegram import Update
from telegram.ext import ContextTypes

from telegram_bot import api_client, reminders
from telegram_bot import store as bot_store
from telegram_bot.api_client import BackendError
from telegram_bot.keyboards import PREMIUM_BUTTON, community_rows, inline_keyboard, web_app_url

LOGIN_FLOW_KEY = "login_flow"  # context.user_data entry while the guided flow is mid-way -
# {"step": "identifier"} right after the Login button/bare /login, then {"step": "password",
# "identifier": ...} once the identifier has been typed.


async def login_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # effective_message, not message: also called from bot.py's menu_callback with a
    # CallbackQuery-type Update when the main menu's Login button is tapped - that carries no
    # args either, so it starts the same guided prompt flow as typing bare /login.
    args = context.args or []
    if len(args) == 2:
        # The one-line power-user shortcut - kept working unchanged alongside the guided flow,
        # same as /exam's and /explain's typed forms coexisting with their own guided buttons.
        identifier, password = args
        await _do_login(update, context, update.effective_user.id, identifier, password, delete_message=True)
        return
    if args:
        # Wrong number of typed args (not zero) - still a usage error, not a reason to start a
        # fresh guided flow underneath a half-typed command.
        await update.effective_message.reply_text(
            "Usage: /login <email> <password>, or just tap 🔐 Log in.\n"
            "No account yet? Tap ✨ Create account."
        )
        return

    context.user_data[LOGIN_FLOW_KEY] = {"step": "identifier"}
    await update.effective_message.reply_text(
        "Type the email you used to sign up.\n(An older account made with a phone number: type that number.)"
    )


async def login_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Free text while the guided /login flow above is waiting for the identifier or the
    password. Silently ignores everything else, same convention as exam_text_handler/
    explain_text_handler registered on the same filter (each checks its own state)."""
    flow = context.user_data.get(LOGIN_FLOW_KEY)
    if not flow:
        return

    if flow["step"] == "identifier":
        flow["identifier"] = update.message.text.strip()
        flow["step"] = "password"
        await update.message.reply_text("Now type your password. I will delete it from the chat after you send it.")
        return

    # step == "password"
    identifier = flow["identifier"]
    password = update.message.text
    context.user_data.pop(LOGIN_FLOW_KEY, None)  # one-shot: the next message needs a fresh /login
    await _do_login(update, context, update.effective_user.id, identifier, password, delete_message=True)


async def _do_login(
    update: Update, context: ContextTypes.DEFAULT_TYPE, telegram_user_id: int, identifier: str, password: str,
    delete_message: bool,
) -> None:
    """Shared by the typed one-liner and the guided flow's final step, so success/failure/
    message-deletion handling is written once. In the guided flow, the message being deleted
    contains ONLY the password (not identifier+password together like the old one-liner) -
    strictly less plaintext password exposure left in the chat than before this flow existed."""
    try:
        linked = await asyncio.to_thread(api_client.link_account, telegram_user_id, identifier, password)
    except BackendError as e:
        if e.status_code == 429:
            await update.message.reply_text("Too many tries. Wait a minute, then tap 🔐 Log in again.")
        elif e.status_code == 401:
            await update.message.reply_text(
                "Wrong email or password. Tap 🔐 Log in to try again.\n"
                "Forgot your password? Reset it on the website.",
                reply_markup=inline_keyboard([[("🔑 Reset password", f"{web_app_url()}/forgot-password")]]),
            )
        else:
            await update.message.reply_text("Couldn't log you in right now. Please try again in a minute.")
        return
    finally:
        if delete_message:
            try:
                await update.message.delete()
            except Exception:
                pass  # best-effort; not fatal if the bot lacks delete permission

    await welcome_linked(update, context, linked)


async def link_by_code(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str) -> None:
    """/start link_<code>: the student tapped Connect Telegram in the web or Android app, already logged in there."""
    try:
        linked = await asyncio.to_thread(api_client.link_account_by_code, update.effective_user.id, code)
    except BackendError as e:
        await update.effective_message.reply_text(
            str(e.detail) if e.status_code == 401 else "Couldn't connect right now. Please try again in a minute."
        )
        return
    await welcome_linked(update, context, linked)


async def welcome_linked(update: Update, context: ContextTypes.DEFAULT_TYPE, linked: dict) -> None:
    """After a successful link: the free-trial gift, if this link started one, the menu, and the channel and group
    as link buttons. The group link comes with a new trial; otherwise from the profile, which has it only for
    subscribers."""
    group_url = linked.get("private_group_url")
    if linked.get("trial_ends_at"):
        await update.effective_message.reply_text(
            f"🎁 Welcome gift: everything is unlocked free until {linked['trial_ends_at'][:10]}. "
            "Practise every day and see how far you get.\n\n"
            "After that, Get Premium to keep unlimited answers.",
            reply_markup=inline_keyboard([[PREMIUM_BUTTON]]),
        )
    elif not group_url:
        try:
            group_url = (await asyncio.to_thread(api_client.profile, update.effective_user.id)).get("private_group_url")
        except BackendError:
            pass
    from telegram_bot import menu  # imported here: menu.py imports this module

    await menu.send_keyboard(
        update, context,
        "Logged in! Your menu is at the bottom of the chat:\n"
        "📝 Practice: multiple-choice questions from your textbooks\n"
        "🎓 Grade 12 exams: real national exam questions\n"
        "❓ Ask about a topic: ask about anything in your books\n"
        "⏰ Reminders: a daily practice reminder",
    )
    rows = community_rows(group_url)
    if rows:
        await update.effective_message.reply_text(
            "Daily questions and study tips on Telegram:", reply_markup=inline_keyboard(rows)
        )


async def logout_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Forget the saved login and the daily reminder (useful on a shared phone). effective_message,
    not message: also called from bot.py's menu_callback when the main menu's Logout button is
    tapped - this one needs no typed input at all, so the button form fully replaces typing it."""
    uid = update.effective_user.id
    api_client.logout(uid)
    bot_store.get_store().drop_reminder(uid)
    reminders.cancel_reminder(context.application.job_queue, uid)
    from telegram_bot import menu  # imported here: menu.py imports this module

    await menu.send_keyboard(update, context, "Logged out. Your reminder is off too. Tap 🔐 Log in to come back.")

"""Admin: delete a student's account by email.

🛠 Admin -> 🗑 Delete account (menu.py asks for the email), or /delete_account <email>. The bot shows whose account it
is and deletes it only after the admin taps Delete; the backend checks is_admin on both steps, refuses admin accounts,
and refuses while the student has referral money that was not paid out.
"""
import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from telegram_bot import api_client
from telegram_bot.api_client import BackendError

DELETE_KEY = "delete_account"  # context.user_data: {"email", "user_id"} waiting for the admin's Delete tap
LOGIN_FIRST = "Please log in first: tap 🔐 Login below."


def _problem(e: BackendError) -> str:
    return "This is for admins only." if e.detail == "Admin access required" else str(e.detail)


async def delete_account_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/delete_account <email>"""
    if len(context.args or []) != 1:
        await update.effective_message.reply_text("Usage: /delete_account <student's email>")
        return
    await show_account(update, context, context.args[0])


async def show_account(update: Update, context: ContextTypes.DEFAULT_TYPE, email: str) -> None:
    context.user_data.pop(DELETE_KEY, None)
    uid = update.effective_user.id
    if not api_client.is_logged_in(uid):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return
    try:
        account = await asyncio.to_thread(api_client.find_account, uid, email)
    except BackendError as e:
        await update.effective_message.reply_text(_problem(e))
        return
    context.user_data[DELETE_KEY] = {"email": email, "user_id": account["user_id"]}
    lines = [
        "Delete this account?",
        "",
        f"Name: {account['full_name'] or '(none)'}",
        f"Email: {account['email'] or '(none)'}",
        *([f"Phone: {account['phone_number']}"] if account["phone_number"] else []),
        f"Grade: {account['grade_level'] or '(none)'}",
        f"Joined: {account['created_at'][:10]}",
        f"Subscription: {'ACTIVE, it will be lost' if account['has_active_subscription'] else 'none'}",
        "",
        "Their progress, plan and login are removed for good. This can't be undone.",
    ]
    await update.effective_message.reply_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup([[
            # the id in the button ties it to THIS account, so an older message's button can't delete a later one
            InlineKeyboardButton("🗑 Delete", callback_data=f"DA|{account['user_id']}"),
            InlineKeyboardButton("Cancel", callback_data="DA|cancel"),
        ]]),
    )


async def delete_account_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    choice = query.data.split("|", 1)[1]
    pending = context.user_data.get(DELETE_KEY)
    if choice == "cancel":
        context.user_data.pop(DELETE_KEY, None)
        await query.edit_message_text("Cancelled. Nothing was deleted.")
        return
    if not pending or pending["user_id"] != choice:
        await query.edit_message_text("That request expired. Open 🛠 Admin → Delete account again.")
        return
    context.user_data.pop(DELETE_KEY)
    try:
        await asyncio.to_thread(api_client.delete_account, update.effective_user.id, pending["email"], choice)
    except BackendError as e:
        await query.edit_message_text(f"Not deleted. {_problem(e)}")
        return
    await query.edit_message_text(f"Deleted the account of {pending['email']}.")

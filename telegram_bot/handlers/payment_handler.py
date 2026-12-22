"""
/status — show the student's plan: Premium and until when, or how many free uses are left
/subscribe — shows manual-transfer instructions for the one-year plan

Proof of payment: the Account menu's "Send payment receipt" button asks for the transaction id, then takes
the next photo (telegram_bot/menu.py); a photo captioned "/submit_receipt <transaction_id>" still works too.
The backend checks it automatically first (reads the receipt, compares the transaction id and
amount against what you typed) and only falls back to a human admin when it isn't confident -
see backend/payments/receipt_verification.py.

Admin-only (the backend checks the calling account's is_admin flag, not this file):
/pending_payments — list payments awaiting manual review, each with Approve/Reject buttons.
/grant <phone or email> [days] — free access without payment (e.g. a school ambassador), default 365 days.
/pending_payouts — list referral payout requests with the amount and the account to send it to,
each with Mark paid/Reject buttons (the same buttons are on the push sent when a student asks).
The same Approve/Reject buttons also appear on the notification pushed straight to an admin's
chat the moment a receipt needs review (backend/payments/admin_notify.py) - both call the same
payment_review_callback below.
"""
import asyncio
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from telegram_bot import api_client
from telegram_bot.api_client import BackendError
from telegram_bot.keyboards import LOGIN_FIRST, inline_keyboard, premium_markup
from telegram_bot.photos import mark_photo_used

# context.user_data entry set by the Account menu's "Send receipt" flow once the transaction id is typed:
# {"transaction_id": ...}; the next photo is then taken as the receipt
RECEIPT_KEY = "receipt_flow"



def subscribe_instructions(config: dict) -> str:
    """The price and receiving accounts come from the backend's /v1/auth/public-config, the one place
    they are set, so a price change never needs a bot release."""
    return (
        "One payment, a full year of unlimited access:\n"
        f"1. Send {config['subscription_price_etb']:g} ETB to either:\n"
        f"   • Telebirr: {config['payment_telebirr_number']}\n"
        f"     Name: {config['payment_account_name']}\n"
        f"   • CBE: {config['payment_cbe_account']}\n"
        f"     Name: {config['payment_account_name']}\n"
        "   Check this name before you send.\n"
        "2. Take a screenshot of the payment message.\n"
        "3. Tap 📤 Send payment receipt below, type the transaction number, then send the screenshot.\n\n"
        "We check most receipts in a few seconds. If the photo is unclear, a person checks it, usually the same day."
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # effective_message, not message: also called from bot.py's menu_callback with a
    # CallbackQuery-type Update when the main menu's My Status button is tapped.
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return

    try:
        data = await asyncio.to_thread(api_client.get_entitlement, telegram_user_id)
    except BackendError:
        await update.effective_message.reply_text("Couldn't check your status right now — try again shortly.")
        return

    if data["has_active_subscription"]:
        await update.effective_message.reply_text(premium_active_text(data))
    else:
        used, quota = data["free_actions_used"], data["free_actions_quota"]
        await update.effective_message.reply_text(
            f"Free plan: you have used {used} of {quota} free uses.\n\n"
            "Get Premium for unlimited use and explanations for a full year.",
            reply_markup=premium_markup(),
        )


def premium_active_text(entitlement: dict) -> str:
    until = (entitlement.get("subscription_expires_at") or "")[:10]
    return "⭐ You have Premium: unlimited answers and explanations" + (f" until {until}." if until else ".")


async def subscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # effective_message, not message: also called from bot.py's menu_callback (the main menu's
    # Subscribe button), which carries no args either.
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return
    try:
        # a subscriber who taps ⭐ Premium is told their plan instead of being asked to pay again
        entitlement = await asyncio.to_thread(api_client.get_entitlement, telegram_user_id)
        if entitlement["has_active_subscription"]:
            await update.effective_message.reply_text(premium_active_text(entitlement))
            return
        config = await asyncio.to_thread(api_client.public_config)
    except BackendError:
        await update.effective_message.reply_text("Couldn't load the payment details right now. Please try again in a minute.")
        return
    await update.effective_message.reply_text(
        subscribe_instructions(config),
        reply_markup=inline_keyboard([[("📤 Send payment receipt", "m|receipt")]]),
    )


async def receipt_photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """A photo sent with caption '/submit_receipt <transaction_id>'. Silently does nothing if
    the caption doesn't start with /submit_receipt, so it never interferes with
    exam_photo_handler's own '/exam ...'-captioned photos registered on the same update."""
    caption = update.effective_message.caption or ""
    # the Account menu's "Send receipt" button asked for the transaction id first (menu.py)
    waiting = context.user_data.get(RECEIPT_KEY)
    if not caption.startswith("/submit_receipt") and not waiting:
        return
    mark_photo_used(update, context)

    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return

    if caption.startswith("/submit_receipt"):
        parts = caption.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            await update.effective_message.reply_text(
                "Caption format: /submit_receipt <the transaction id from your receipt>"
            )
            return
        transaction_id = parts[1].strip()
    else:
        transaction_id = waiting["transaction_id"]
    context.user_data.pop(RECEIPT_KEY, None)

    # a photo, or an image sent as a file (the backend converts either to JPEG)
    attachment = update.effective_message.photo[-1] if update.effective_message.photo else update.effective_message.document
    file = await attachment.get_file()
    await submit_receipt(update, transaction_id, bytes(await file.download_as_bytearray()))


async def submit_receipt(update: Update, transaction_id: str, photo_bytes: bytes) -> None:
    """Sends the receipt to the backend and tells the student the outcome. Shared by the photo handler above and
    the kept-photo path (photos.py, then menu.py's awaiting_text_handler once the number is typed)."""
    await update.effective_message.reply_text("Checking your receipt...")
    try:
        result = await asyncio.to_thread(api_client.submit_receipt, update.effective_user.id, transaction_id, photo_bytes)
    except BackendError as e:
        await update.effective_message.reply_text(f"Couldn't submit that receipt: {e.detail}")
        return

    await update.effective_message.reply_text(result["message"])


def _review_keyboard(payment_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Approve", callback_data=f"PM|approve|{payment_id}"),
                InlineKeyboardButton("Reject", callback_data=f"PM|reject|{payment_id}"),
            ]
        ]
    )


async def pending_payments_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return

    try:
        pending = await asyncio.to_thread(api_client.list_pending_payments, telegram_user_id)
    except BackendError as e:
        if e.status_code == 403:
            await update.effective_message.reply_text("This command is for admins only.")
            return
        await update.effective_message.reply_text("Couldn't load pending payments right now — try again shortly.")
        return

    if not pending:
        await update.effective_message.reply_text("No payments are waiting for review.")
        return

    for p in pending:
        text = (
            f"Student: {p['student_name']}\n"
            f"Amount: {p['amount_etb']} ETB\n"
            f"Submitted transaction id: {p['submitted_transaction_id']}\n"
            f"Why it needs review: {p['verification_note']}"
        )
        await update.effective_message.reply_text(text, reply_markup=_review_keyboard(p["payment_id"]))


async def payment_review_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles the Approve/Reject buttons, whether they came from /pending_payments or a pushed
    admin_notify.py notification (both use the same 'PM|approve|<id>' / 'PM|reject|<id>' data)."""
    query = update.callback_query
    await query.answer()
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(LOGIN_FIRST)
        return

    _, action, payment_id = query.data.split("|", 2)
    try:
        if action == "approve":
            await asyncio.to_thread(api_client.approve_payment, telegram_user_id, payment_id)
            outcome = "Approved — subscription granted/extended."
        else:
            await asyncio.to_thread(api_client.reject_payment, telegram_user_id, payment_id)
            outcome = "Rejected."
    except BackendError as e:
        if e.status_code == 403:
            await query.message.reply_text("This action is for admins only.")
            return
        if e.status_code == 409:
            outcome = "Already reviewed by someone else."
        else:
            await query.message.reply_text(f"Couldn't update that payment: {e.detail}")
            return

    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(outcome)


def _payout_keyboard(payout_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Mark paid", callback_data=f"RP|paid|{payout_id}"),
                InlineKeyboardButton("Reject", callback_data=f"RP|reject|{payout_id}"),
            ]
        ]
    )


async def pending_payouts_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return

    try:
        pending = await asyncio.to_thread(api_client.list_pending_payouts, telegram_user_id)
    except BackendError as e:
        if e.status_code == 403:
            await update.effective_message.reply_text("This command is for admins only.")
            return
        await update.effective_message.reply_text("Couldn't load payout requests right now — try again shortly.")
        return

    if not pending:
        await update.effective_message.reply_text("No referral payouts are waiting.")
        return

    total = sum(p["amount_etb"] for p in pending)
    await update.effective_message.reply_text(f"{len(pending)} payout(s) waiting, {total:.2f} ETB in total.")
    for p in pending:
        await update.effective_message.reply_text(p["text"], reply_markup=_payout_keyboard(p["payout_id"]))


async def payout_review_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """The Mark paid/Reject buttons, from /pending_payouts or the push sent when a student asks."""
    query = update.callback_query
    await query.answer()
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await query.message.reply_text(LOGIN_FIRST)
        return

    _, action, payout_id = query.data.split("|", 2)
    try:
        await asyncio.to_thread(api_client.review_payout, telegram_user_id, payout_id, action)
        outcome = "Marked paid. The student has been told." if action == "paid" else "Rejected. The amount is back in the student's balance."
    except BackendError as e:
        if e.status_code == 403:
            await query.message.reply_text("This action is for admins only.")
            return
        if e.status_code == 409:
            outcome = "Already handled by someone else."
        else:
            await query.message.reply_text(f"Couldn't update that payout: {e.detail}")
            return

    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(outcome)


async def grant_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/grant <phone or email> [more phones or emails...] [days]: several at once for a class that
    paid a group price together."""
    telegram_user_id = update.effective_user.id
    if not api_client.is_logged_in(telegram_user_id):
        await update.effective_message.reply_text(LOGIN_FIRST)
        return
    args = context.args or []
    days = 365
    if len(args) >= 2 and args[-1].isdigit():
        days = int(args[-1])
        args = args[:-1]
    identifiers = parse_identifiers(" ".join(args))
    if not identifiers:
        await update.effective_message.reply_text(
            "Usage: /grant <phone or email> [more...] [days]\nExamples: /grant 0912345678 180\n"
            "/grant 0911111111 0922222222 0933333333 365  (a whole class)"
        )
        return
    await grant_access(update, identifiers, days)


def parse_identifiers(text: str) -> list[str]:
    """Phones or emails separated by spaces, commas, semicolons or new lines."""
    return [a.strip(",; ") for a in text.replace(",", " ").replace(";", " ").split() if a.strip(",; ")]


async def grant_access(update: Update, identifiers: list[str], days: int) -> None:
    """Free access for each student; shared by /grant and the Admin menu's Grant access button."""
    telegram_user_id = update.effective_user.id
    lines = []
    for identifier in identifiers:
        try:
            result = await asyncio.to_thread(api_client.grant_subscription, telegram_user_id, identifier, days)
        except BackendError as e:
            if e.status_code == 403:
                await update.effective_message.reply_text("This command is for admins only.")
                return
            lines.append(f"✗ {identifier}: {e.detail}")
            continue
        lines.append(f"✓ {result['student_name']}: free access until {result['expires_at'][:10]}")
    lines.append("Students linked to the bot have been told on Telegram.")
    await update.effective_message.reply_text("\n".join(lines))

"""A photo nothing was waiting for. The exam-question handler and the receipt handler each take a photo only when
their own flow asked for one; a student who sends a receipt or a question photo straight away (the most natural
thing to do) used to get no answer at all. Each of those handlers marks the photo it used, and this handler, which
runs after both, asks what an unused photo is and keeps it, so the student does not have to send it again.

  ph|receipt   start the receipt flow with the kept photo: only the transaction number is asked for
  ph|exam      start the solve flow with the kept photo: solved once the subject is picked
"""
from telegram import Update
from telegram.ext import ContextTypes

from telegram_bot import api_client
from telegram_bot.keyboards import LOGIN_FIRST, inline_keyboard

USED_KEY = "photo_used"  # context.user_data: the update_id of the last photo a handler acted on
KEPT_KEY = "photo_kept"  # context.user_data: file_id of the unused photo while the student says what it is


def mark_photo_used(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data[USED_KEY] = update.update_id


async def unused_photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.effective_chat.type != "private":
        return
    if context.user_data.get(USED_KEY) == update.update_id:
        return
    message = update.effective_message
    attachment = message.photo[-1] if message.photo else message.document
    if attachment is None:
        return
    if not api_client.is_logged_in(update.effective_user.id):
        await message.reply_text(LOGIN_FIRST)
        return
    context.user_data[KEPT_KEY] = attachment.file_id
    await message.reply_text(
        "Got your photo. What is it?",
        reply_markup=inline_keyboard([[("📤 It's a payment receipt", "ph|receipt")], [("📷 It's an exam question", "ph|exam")]]),
    )


async def photo_choice_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    file_id = context.user_data.pop(KEPT_KEY, None)
    if file_id is None:
        await query.edit_message_text("That photo is no longer waiting. Please send it again.")
        return
    from telegram_bot import menu  # imported here: menu.py imports the handlers that import this module
    from telegram_bot.handlers import exam_handler

    if query.data == "ph|receipt":
        await query.edit_message_text("A payment receipt.")
        await menu.receipt_start(update, context, photo_file_id=file_id)
    else:
        await query.edit_message_text("An exam question.")
        await exam_handler.start_flow(update, context, photo_file_id=file_id)

import logging
import os

from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatJoinRequestHandler,
    CommandHandler,
    InlineQueryHandler,
    MessageHandler,
    PollAnswerHandler,
    filters,
)

from telegram_bot import channel_posts, growth, inline_quiz, mass_challenge, menu, photos, reminders, weekly_report
from telegram_bot.handlers.schools_handler import add_school_command, ambassador_command, schools_command
from telegram_bot import store as bot_store
from telegram_bot.config import TELEGRAM_BOT_TOKEN
from telegram_bot.handlers.account_admin_handler import delete_account_callback, delete_account_command
from telegram_bot.handlers.auth_handler import login_command, login_text_handler, logout_command
from telegram_bot.handlers.esslce_handler import (
    esslce_callback,
    esslce_command,
    esslce_text_handler,
    weekly_practice_callback,
)
from telegram_bot.handlers.exam_handler import (
    exam_callback,
    exam_command,
    exam_photo_handler,
    exam_text_handler,
)
from telegram_bot.handlers.explain_handler import (
    explain_callback,
    explain_command,
    explain_text_handler,
)
from telegram_bot.handlers.payment_handler import (
    payment_review_callback,
    pending_payments_command,
    pending_payouts_command,
    grant_command,
    payout_review_callback,
    receipt_photo_handler,
    status_command,
    subscribe_command,
)
from telegram_bot.handlers.practice_handler import (
    practice_callback,
    practice_command,
    progress_command,
)
from telegram_bot.handlers.reminder_handler import remind_callback, remind_command

logger = logging.getLogger(__name__)

async def post_init(application: Application) -> None:
    """Runs once at start-up: Telegram's "/" menu lists only Start (everything else is a button,
    telegram_bot/menu.py), then every saved daily reminder is brought back."""
    await application.bot.set_my_commands(menu.COMMANDS)
    if application.job_queue is None:
        logger.warning(
            'Daily reminders are OFF: install them with  pip install "python-telegram-bot[job-queue]"'
        )
        return
    restored = reminders.restore_all(
        application.job_queue, bot_store.get_store(), reminders.local_tz()
    )
    logger.info("Restored %d daily reminder(s)", restored)

    tz = reminders.local_tz()
    if mass_challenge.schedule_daily_event(application.job_queue, tz):
        logger.info("Scheduled daily mass-challenge event")
    else:
        logger.info("Daily mass-challenge event is OFF (TELEGRAM_PRIVATE_GROUP_ID not set)")
    mass_challenge.schedule_headsup(application.job_queue, tz)
    mass_challenge.schedule_sweep(application.job_queue, tz)
    mass_challenge.schedule_streak_nudge(application.job_queue, tz)
    weekly_report.schedule_weekly_report(application.job_queue, tz)
    growth.schedule_nudges(application.job_queue, tz)
    if channel_posts.schedule_channel_posts(application.job_queue, tz):
        logger.info("Scheduled daily channel posts to %s", channel_posts.CHANNEL_CHAT_ID)
    else:
        logger.info("Channel posts are OFF (CHANNEL_POSTS=off, or no public channel to post to)")
    await mass_challenge.resume_after_restart(application)


def build_application() -> Application:
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).post_init(post_init).build()

    # The button interface (menu.py). Each group runs at most one handler per update, in group order:
    # -3 sends the keyboard to someone who has none yet and lets the update continue; -2 turns a tapped
    # button into its action and stops the update; -1 takes the value a guided action asked for and stops
    # it. Both stop the update so the text never reaches the "waiting for typed input" handlers below.
    private_text = filters.ChatType.PRIVATE & filters.TEXT
    app.add_handler(MessageHandler(private_text, menu.first_message_keyboard), group=-3)
    app.add_handler(MessageHandler(private_text & ~filters.COMMAND, menu.menu_text_handler), group=-2)
    app.add_handler(MessageHandler(private_text & ~filters.COMMAND, menu.awaiting_text_handler), group=-1)
    app.add_handler(CommandHandler("start", menu.start_command))
    app.add_handler(CallbackQueryHandler(menu.menu_callback, pattern=r"^m\|"))
    app.add_handler(CommandHandler("login", login_command))
    app.add_handler(CommandHandler("logout", logout_command))
    app.add_handler(CommandHandler("practice", practice_command))
    app.add_handler(CommandHandler("progress", progress_command))
    app.add_handler(CommandHandler("remind", remind_command))
    app.add_handler(CallbackQueryHandler(remind_callback, pattern=r"^rm\|"))
    app.add_handler(CallbackQueryHandler(practice_callback, pattern=r"^p[a-z]"))
    app.add_handler(CommandHandler("esslce", esslce_command))
    app.add_handler(CallbackQueryHandler(esslce_callback, pattern=r"^e[a-z]"))
    app.add_handler(CommandHandler("explain", explain_command))
    app.add_handler(CallbackQueryHandler(explain_callback, pattern=r"^d[a-z]"))
    app.add_handler(CommandHandler("exam", exam_command))
    app.add_handler(CallbackQueryHandler(exam_callback, pattern=r"^x[a-z]"))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("subscribe", subscribe_command))
    app.add_handler(CommandHandler("pending_payments", pending_payments_command))
    app.add_handler(CommandHandler("pending_payouts", pending_payouts_command))
    app.add_handler(CommandHandler("grant", grant_command))
    app.add_handler(CommandHandler("delete_account", delete_account_command))
    app.add_handler(CallbackQueryHandler(delete_account_callback, pattern=r"^DA\|"))
    app.add_handler(CommandHandler("channel_stats", channel_posts.channel_stats_command))
    app.add_handler(CommandHandler("add_school", add_school_command))
    app.add_handler(CommandHandler("ambassador", ambassador_command))
    app.add_handler(CommandHandler("schools", schools_command))
    app.add_handler(CallbackQueryHandler(growth.nudges_off_callback, pattern=r"^nz\|"))
    app.add_handler(CallbackQueryHandler(growth.share_callback, pattern=r"^sh\|"))
    app.add_handler(CallbackQueryHandler(inline_quiz.on_answer_tap, pattern=r"^iq\|"))
    app.add_handler(InlineQueryHandler(inline_quiz.on_inline_query))
    app.add_handler(CallbackQueryHandler(channel_posts.post_now_callback, pattern=r"^cp\|"))
    app.add_handler(CommandHandler("help", menu.help_command))
    app.add_handler(CallbackQueryHandler(payment_review_callback, pattern=r"^PM\|"))
    app.add_handler(CallbackQueryHandler(payout_review_callback, pattern=r"^RP\|"))
    app.add_handler(MessageHandler(filters.PHOTO, exam_photo_handler))
    # Different group (1, not the default 0): both this and exam_photo_handler above must see
    # every photo update, since each one checks its OWN caption prefix and silently no-ops on
    # the other's - PTB only runs one handler per group by default, so two handlers that both
    # match filters.PHOTO need separate groups to both get a chance to run.
    # filters.Document.IMAGE too: a receipt screenshot sent as a file (uncompressed) arrives as a document.
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, receipt_photo_handler), group=1)
    # After both: a photo neither of them used gets "What is it?" buttons instead of silence (photos.py).
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, photos.unused_photo_handler), group=4)
    app.add_handler(CallbackQueryHandler(photos.photo_choice_callback, pattern=r"^ph\|"))
    # free text is only ever acted on while a student is mid-"Ask about this" chat (esslce_text_handler
    # checks session.asking_question_id itself), mid-guided /exam flow (exam_text_handler), mid-guided
    # /login flow (login_text_handler), or mid-guided /explain flow (explain_text_handler) - each
    # checks its own user_data key and silently ignores everything else. PTB only runs the first
    # matching handler within a given group per update, so these four - all plain
    # filters.TEXT & ~filters.COMMAND, all wanting a look at every text update - each need their own
    # group; sharing a group would silently starve whichever one is registered later.
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, esslce_text_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, exam_text_handler), group=1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, login_text_handler), group=2)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, explain_text_handler), group=3)
    app.add_handler(PollAnswerHandler(mass_challenge.on_poll_answer))
    app.add_handler(ChatJoinRequestHandler(mass_challenge.on_join_request))
    app.add_handler(CallbackQueryHandler(mass_challenge.on_ask_ai_callback, pattern=r"^mq\|"))
    app.add_handler(CommandHandler("catchup", mass_challenge.catchup_command))
    app.add_handler(CallbackQueryHandler(weekly_practice_callback, pattern=r"^wp\|"))
    app.add_handler(CallbackQueryHandler(mass_challenge.on_catchup_callback, pattern=r"^mc\|"))
    app.add_handler(CallbackQueryHandler(mass_challenge.on_catchup_answer, pattern=r"^ma\|"))
    return app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # httpx logs every request URL at INFO, and a Telegram Bot API URL contains the bot token -
    # at INFO the token was written to the log on every single request.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if os.environ.get("SENTRY_DSN"):
        # Same project as the backend (both read SENTRY_DSN from the shared .env), told apart by the
        # "service" tag. Sentry's logging integration reports every logger.exception() call, which
        # is how the bot already records a failed send, a failed backend call or a job error.
        import sentry_sdk

        sentry_sdk.init(dsn=os.environ["SENTRY_DSN"], environment=os.environ.get("ENVIRONMENT", "development"))
        sentry_sdk.set_tag("service", "telegram_bot")
    build_application().run_polling()


if __name__ == "__main__":
    main()

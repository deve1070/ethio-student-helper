"""Shared keyboard builders and button texts reused across the bot's flows: the grade row, inline keyboards whose
buttons may be links, the "Get Premium" button, and the channel and group link buttons."""
import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from telegram_bot import api_client
from telegram_bot.api_client import BackendError
from telegram_bot.config import TELEGRAM_CHANNEL_URL

# Said to a student who is not logged in. Both ways in are buttons on the logged-out keyboard (menu.py).
LOGIN_FIRST = "Please log in first: tap 🔐 Log in below. New here? Tap ✨ Create account."

# Opens the subscribe instructions (menu.py's m|subscribe action) from any message.
PREMIUM_BUTTON = ("⭐ Get Premium", "m|subscribe")
CHANNEL_LABEL = "📣 Our channel"
GROUP_LABEL = "👥 Daily challenge group"


def grade_keyboard(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(f"Grade {g}", callback_data=f"{prefix}|{g}") for g in (9, 10, 11, 12)]]
    )


def inline_keyboard(rows) -> InlineKeyboardMarkup | None:
    """Rows of (label, value): a value that is a web address becomes a link button, any other value is the
    button's callback data. None for no rows, so a message can be sent without a keyboard."""
    if not rows:
        return None
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(label, url=value) if value.startswith(("https://", "http://"))
                else InlineKeyboardButton(label, callback_data=value)
                for label, value in row
            ]
            for row in rows
        ]
    )


def premium_markup() -> InlineKeyboardMarkup:
    return inline_keyboard([[PREMIUM_BUTTON]])


def community_rows(group_url: str | None = None) -> list:
    """Link rows for the public channel and, when given, the daily challenge group (its link comes from the
    student's profile, which has it only for subscribers or during the free trial)."""
    rows = []
    if TELEGRAM_CHANNEL_URL:
        rows.append([(CHANNEL_LABEL, TELEGRAM_CHANNEL_URL)])
    if group_url:
        rows.append([(GROUP_LABEL, group_url)])
    return rows


_web_app_url: list[str] = []  # read once from /public-config


def web_app_url() -> str:
    """The website (signup, password reset). From the backend's public settings, read once; the default site
    when the backend cannot be reached, so a link button is never left without an address."""
    if not _web_app_url:
        try:
            _web_app_url.append(api_client.public_config()["web_app_url"].rstrip("/"))
        except (BackendError, KeyError):
            return "https://esh.fidelhub.com"
    return _web_app_url[0]


async def profile_grade(telegram_user_id: int) -> int | None:
    """The grade saved on the student's account, so a flow can start at "choose a subject" instead of asking
    the grade every time. None when it is not set or the backend cannot be reached."""
    try:
        grade = (await asyncio.to_thread(api_client.profile, telegram_user_id)).get("grade_level")
    except BackendError:
        return None
    return grade if grade in (9, 10, 11, 12) else None

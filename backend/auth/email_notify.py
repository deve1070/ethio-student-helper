"""Send a plain email through Resend's HTTP API (https://resend.com/docs/api-reference/emails/send-email).
Used by api/routes_auth.py's password-reset flow; the free plan allows 100 emails a day and 3,000 a month,
and Resend answers 429 once a limit is reached, which is reported as "busy" so the caller can tell the
student to try later or use Telegram instead of showing a generic failure."""

from typing import Literal

import httpx

from config.settings import settings
from utils.logging import logger

RESEND_URL = "https://api.resend.com/emails"

EmailResult = Literal["sent", "busy", "failed", "unavailable"]


def email_configured() -> bool:
    return bool(settings.RESEND_API_KEY and settings.EMAIL_FROM)


def send_email(to: str, subject: str, text: str) -> EmailResult:
    """"sent" when Resend accepted the email, "busy" when it refused because a sending limit was reached,
    "failed" for any other refusal or network error, "unavailable" when no provider is configured. The
    recipient's address is never written to the log."""
    if not email_configured():
        return "unavailable"
    message = {"from": settings.EMAIL_FROM, "to": [to], "subject": subject, "text": text}
    if settings.EMAIL_REPLY_TO:
        message["reply_to"] = settings.EMAIL_REPLY_TO
    try:
        response = httpx.post(
            RESEND_URL,
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
            json=message,
            timeout=15,
        )
    except httpx.HTTPError as e:
        logger.warning(f"Email send failed: {e}")
        return "failed"
    if response.status_code == 429:
        logger.warning(f"Email provider limit reached: {response.text[:200]}")
        return "busy"
    if response.status_code >= 400:
        logger.warning(f"Email send refused ({response.status_code}): {response.text[:200]}")
        return "failed"
    return "sent"

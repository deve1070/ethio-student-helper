"""One-tap linking of the Telegram bot to an account that is already logged in on the web or Android app.

The app asks for a link (POST /v1/auth/telegram-link-code) and opens t.me/<bot>?start=link_<code>. Telegram sends the
bot "/start link_<code>", and the bot exchanges the code (POST /v1/auth/telegram-link-by-code, bot token only) for a
login, so the student never types an email or password into the chat.

The code is not stored anywhere: it holds the account id and an expiry time, signed with JWT_SECRET_KEY, so only this
server can make one. Telegram allows 64 characters after /start; "link_" and the code use 48.
"""

import base64
import hashlib
import hmac
import time
import uuid

from config.settings import settings

LINK_CODE_SECONDS = 600
_SIG_BYTES = 12


def _sign(payload: bytes) -> bytes:
    key = hashlib.sha256(b"telegram-link:" + settings.JWT_SECRET_KEY.encode()).digest()
    return hmac.new(key, payload, hashlib.sha256).digest()[:_SIG_BYTES]


def make_link_code(user_id: uuid.UUID, now: float | None = None) -> str:
    expires = int((now if now is not None else time.time()) + LINK_CODE_SECONDS)
    payload = user_id.bytes + expires.to_bytes(4, "big")
    return base64.urlsafe_b64encode(payload + _sign(payload)).decode().rstrip("=")


def read_link_code(code: str, now: float | None = None) -> uuid.UUID | None:
    """The account id in a valid, unexpired code; None for anything else."""
    try:
        raw = base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))
    except (ValueError, TypeError):
        return None
    if len(raw) != 16 + 4 + _SIG_BYTES:
        return None
    payload, sig = raw[:20], raw[20:]
    if not hmac.compare_digest(sig, _sign(payload)):
        return None
    if int.from_bytes(payload[16:], "big") < (now if now is not None else time.time()):
        return None
    return uuid.UUID(bytes=payload[:16])

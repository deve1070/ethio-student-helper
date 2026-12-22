from pydantic import field_validator
from pydantic_settings import BaseSettings

from .constants import ALLOWED_TYPES, MAX_FILE_SIZE, MAX_TOTAL_SIZE


class Settings(BaseSettings):
    # "development" locally, "production" in Render's dashboard — gates the
    # startup checks and CORS/localhost behavior in main.py.
    ENVIRONMENT: str = "development"

    # Optional settings with defaults
    MAX_FILE_SIZE: int = MAX_FILE_SIZE
    MAX_TOTAL_SIZE: int = MAX_TOTAL_SIZE
    ALLOWED_TYPES: list = ALLOWED_TYPES

    # Relational database (users, textbooks/chunks metadata, exam cache,
    # credits, payments — see docs/data-model-api.md). In production this is
    # a Supabase Postgres connection string, set via the DATABASE_URL env var.
    DATABASE_URL: str = (
        "postgresql+psycopg2://postgres:postgres@localhost:5432/ethio_student_helper"
    )

    # Same database as DATABASE_URL, but on the psycopg3 driver langchain-postgres
    # requires (SQLAlchemy's own engine above stays on psycopg2 — the two drivers
    # coexist fine, each on its own connection string scheme).
    VECTOR_DATABASE_URL: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/ethio_student_helper"
    )

    # Supabase Storage (exam diagram photos, payment receipts) — empty locally,
    # where exams/store.py and routes_payments.py fall back to reading/writing
    # local disk directly instead.
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""

    # CORS — the Vercel frontend origin(s), comma-separated. Localhost is always
    # allowed for local dev regardless of this setting.
    ALLOWED_ORIGINS: str = ""

    # Payments: manual receipt + admin approval (Chapa dropped — no TIN/business
    # registration, see esh_payments_manual_receipt memory). TELEGRAM_BOT_TOKEN is
    # read here (not just by telegram_bot/config.py) so the backend can push a
    # receipt-needs-review notification straight to an admin's Telegram chat.
    TELEGRAM_BOT_TOKEN: str = ""
    RECEIPTS_DIR: str = "receipts"
    # What a year's subscription costs, and the two accounts students send it to. The web app and
    # the bot read all three from /v1/auth/public-config, so changing them here changes them everywhere.
    SUBSCRIPTION_PRICE_ETB: float = 300.0
    PAYMENT_TELEBIRR_NUMBER: str = "0909575318"
    PAYMENT_CBE_ACCOUNT: str = "1000198942948"
    # The name the Telebirr number and the CBE account are registered to, shown beside them so a student can check
    # they are paying the right person.
    PAYMENT_ACCOUNT_NAME: str = "Dawit Mekonnen Kassa"
    # What a student earns when someone they referred makes a first payment. Each reward is recorded
    # when it is earned (payments/referral.py), so changing this affects only later referrals.
    REFERRAL_REWARD_ETB: float = 50.0
    # Free trial of everything, started when a student first links the Telegram bot (growth/trial.py); 0 turns it off
    TRIAL_DAYS: int = 7
    # A class that subscribes together (an ambassador collects, an admin grants each student with
    # /grant): the price per student, and how many students make a group. Shown in the bot's posts.
    GROUP_PRICE_ETB: float = 250.0
    GROUP_MIN_STUDENTS: int = 10

    # The public Telegram channel every student is invited to, and the bot (both public links). The
    # subscriber-only practice group is TELEGRAM_PRIVATE_GROUP_URL below and is never shown to
    # students who haven't paid. api/routes_auth.py serves both through ProfileResponse and
    # /public-config; telegram_bot/config.py reads the same TELEGRAM_CHANNEL_URL for /help.
    TELEGRAM_CHANNEL_URL: str = "https://t.me/ethio_student_helper"
    TELEGRAM_BOT_URL: str = "https://t.me/esh_bot"
    # The web app's address, for links the bot posts (the channel posts' "Open the app" buttons)
    WEB_APP_URL: str = "https://esh.fidelhub.com"

    # The subscriber-only private group the daily mass-practice event runs in (telegram_bot/
    # mass_challenge.py) - a negative chat id once the owner creates the group and adds the bot as
    # admin; 0 means the feature is off (the bot's scheduled jobs no-op rather than erroring).
    TELEGRAM_PRIVATE_GROUP_ID: int = 0
    # That group's invite link (join requests are approved by the bot, subscribers only). Shown in
    # the app's Profile page to subscribed students only - api/routes_auth.py's ProfileResponse.
    TELEGRAM_PRIVATE_GROUP_URL: str = ""

    # Mass-practice event timing, overridable per environment without a code change.
    # MASS_CHALLENGE_TIME is read only by telegram_bot/config.py (the bot schedules the job, the
    # backend doesn't need to know when it fires) - parsed with reminders.py's existing parse_time().
    MASS_CHALLENGE_QUESTION_COUNT: int = 6
    MASS_CHALLENGE_QUESTION_SECONDS: int = 90  # each poll's open_period; a regular (non-quiz) poll,
    # so nobody sees correctness or an explanation until the group reveal after the last question

    # Shared secret for the small number of backend calls the bot makes that aren't on behalf of
    # any one specific student (creating/fetching today's mass challenge, checking a join request's
    # subscription eligibility, fetching a leaderboard to post) - see auth/dependencies.py's
    # require_bot_internal_token. MUST be overridden in any real deployment; this default is only
    # safe for local dev, same convention as JWT_SECRET_KEY above.
    BOT_INTERNAL_TOKEN: str = "dev-only-change-me"

    @field_validator("GROQ_MODEL", "GEMINI_CHAT_MODEL", "GEMINI_FALLBACK_MODEL")
    @classmethod
    def _clean_model(cls, value: str) -> str:
        # A model id is put into the request as written, and Google answers " gemini-2.5-flash" or
        # "\"gemini-2.5-flash\"" with 400 "unexpected model name format" (measured). Spaces and quotes
        # from a pasted value are dropped, and Google's own "models/" prefix is accepted.
        return value.strip().strip("\"'").strip().removeprefix("models/")

    @field_validator("TELEGRAM_CHANNEL_URL", "TELEGRAM_BOT_URL", "TELEGRAM_PRIVATE_GROUP_URL", "WEB_APP_URL")
    @classmethod
    def _clean_link(cls, value: str) -> str:
        # A link pasted from a message often carries the sentence's full stop or a stray space, and
        # "https://t.me/name." opens a different, missing page.
        return value.strip().rstrip("./,;")

    # Auth — JWT_SECRET_KEY MUST be overridden via environment in any
    # real deployment; this default is only safe for local dev
    JWT_SECRET_KEY: str = "dev-only-change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = (
        60 * 24 * 14
    )  # 2 weeks — students shouldn't have to re-login often

    # Password reset (api/routes_auth.py, db.models.PasswordResetCode): the code goes to the account's
    # email (auth/email_notify.py) and its linked Telegram chat (auth/telegram_notify.py). The expiry is
    # short enough that a code intercepted later is useless, long enough to switch apps and type it in.
    # At most MAX_PER_HOUR codes are sent per account per hour, a repeat request within RESEND_SECONDS
    # of the last code sends nothing new, and a code is spent after MAX_ATTEMPTS wrong guesses.
    PASSWORD_RESET_CODE_EXPIRE_MINUTES: int = 10
    PASSWORD_RESET_MAX_PER_HOUR: int = 3
    PASSWORD_RESET_RESEND_SECONDS: int = 120
    PASSWORD_RESET_MAX_ATTEMPTS: int = 5

    # Outgoing email through Resend (https://resend.com): an API key and a sender on a domain verified
    # there, e.g. EMAIL_FROM="Ethiopian Student Helper <support@email.fidelhub.com>". Without both, email is
    # not offered and password-reset codes go only to Telegram.
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = ""
    # Where a reply to one of those emails goes. The sending subdomain (email.fidelhub.com) receives no mail,
    # so without this a student's reply would bounce; support@fidelhub.com is forwarded by Porkbun. Empty sends
    # no Reply-To header.
    EMAIL_REPLY_TO: str = "support@fidelhub.com"

    # Retrieval settings
    VECTOR_SEARCH_K: int = 10
    HYBRID_RETRIEVER_WEIGHTS: list = [0.4, 0.6]

    # LLM providers — Groq for chat generation (fast, free tier), Gemini as a
    # second, independent model for cross-checking Groq's own answers
    # (llm/gemini_client.py) — a real second opinion needs a different model
    # family, not another call to the same one.
    # Get free keys at console.groq.com and aistudio.google.com.
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GEMINI_API_KEY: str = ""
    GEMINI_CHAT_MODEL: str = "gemini-3.8-flash"
    # Tried once when GEMINI_CHAT_MODEL is overloaded or down (llm/gemini_client.py); "" turns it off.
    # Not gemini-2.5-flash: since 2026-12 Google answers 404 "no longer available to new users" for it.
    GEMINI_FALLBACK_MODEL: str = "gemini-3.5-flash-lite"

    # Embeddings: local, via fastembed (ONNX Runtime, no torch) - NOT an API call, so no
    # key, no rate limit, no per-request cost. Replaced Gemini's embedding API after that
    # free tier's daily quota (1000 embed requests/day, shared across every key tried on
    # this account/network - rotating keys did not get a fresh pool) proved unworkable for
    # a one-time ~28,000-chunk backfill. Measured directly: loading this model costs ~280MB
    # RSS, comfortably under Render's 512MB free tier - the earlier local embedding attempt
    # (sentence-transformers, ~800MB RSS) was ruled out by torch's own runtime overhead, not
    # by the model weights themselves (BAAI/bge-small-en-v1.5 is ~130MB) - fastembed avoids
    # that overhead by running the same model through ONNX Runtime instead of torch.
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"

    # Logging settings
    LOG_LEVEL: str = "INFO"

    # New cache settings with type annotations
    CACHE_DIR: str = "document_cache"
    CACHE_EXPIRE_DAYS: int = 7

    # Error monitoring (Sentry) — optional; main.py only initializes Sentry if this is set,
    # so local dev needs nothing extra.
    SENTRY_DSN: str = ""

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"  # .env is shared with telegram_bot/config.py (e.g. TELEGRAM_BOT_TOKEN),
        # which this Settings class doesn't declare a field for and doesn't need to


settings = Settings()
